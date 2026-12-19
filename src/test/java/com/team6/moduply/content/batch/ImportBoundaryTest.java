package com.team6.moduply.content.batch;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import com.team6.moduply.content.external.service.ExternalContentImportService;
import com.team6.moduply.content.external.dto.ExternalContentImportResult;
import org.junit.jupiter.api.Test;
import org.springframework.batch.core.*;
import org.springframework.batch.core.repository.support.JobRepositoryFactoryBean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.embedded.*;
import org.springframework.transaction.support.*;
import java.time.LocalDate;

class ImportBoundaryTest {
  @Test void imageRollbackDoesNotUndoPage() throws Exception {
    var db = new EmbeddedDatabaseBuilder().generateUniqueName(true).setType(EmbeddedDatabaseType.H2)
        .addScript("classpath:org/springframework/batch/core/schema-h2.sql").build();
    try {
      var jdbc = new JdbcTemplate(db);
      jdbc.execute("create table imported (id int primary key)");
      var manager = new DataSourceTransactionManager(db);
      var transaction = new TransactionTemplate(manager);
      var factory = new JobRepositoryFactoryBean();
      factory.setDataSource(db);
      factory.setTransactionManager(manager);
      factory.afterPropertiesSet();
      var repo = factory.getObject();
      var importer = mock(ExternalContentImportService.class);
      var settings = new ContentImportBatchProperties();
      settings.setTmdbPageStart(1);
      settings.setTmdbPageEnd(1);
      settings.setTmdbLanguage("ko");
      when(importer.importTmdbMovies(1,"ko")).thenAnswer(i -> {
        assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
        transaction.executeWithoutResult(s -> jdbc.update("insert into imported values(1)"));
        assertThrows(IllegalArgumentException.class, () -> transaction.executeWithoutResult(s -> {
          jdbc.update("insert into imported values(2)");
          throw new IllegalArgumentException("invalid image");
        }));
        return new ExternalContentImportResult(1,1,0,0,1);
      });
      when(importer.importTmdbTvSeries(1,"ko")).thenAnswer(i -> {
        transaction.executeWithoutResult(s -> jdbc.update("insert into imported values(3)"));
        return new ExternalContentImportResult(1,1,0,0,0);
      });
      var config = new ContentImportBatchConfig(repo,manager,
          new TmdbContentImportTasklet(importer,settings),new SportsDbContentImportTasklet(importer,settings));
      var job = config.tmdbContentImportJob();
      var execution = repo.createJobExecution(job.getName(),new JobParameters());
      job.execute(execution);
      assertEquals(BatchStatus.COMPLETED,execution.getStatus(),execution.getAllFailureExceptions().toString());
      assertEquals(java.util.List.of(1,3),jdbc.queryForList("select id from imported order by id",Integer.class));
    } finally { db.shutdown(); }
  }

  @Test void singleDailyRequest() throws Exception {
    var settings = new ContentImportBatchProperties();
    settings.setDailySoccerOnly(true);
    settings.setSportsDbSport("Soccer");
    var importer = mock(ExternalContentImportService.class);
    when(importer.importSportsDbDayEvents(any(LocalDate.class),eq("Soccer"),isNull()))
        .thenReturn(new ExternalContentImportResult(0,0,0,0,0));
    new SportsDbContentImportTasklet(importer,settings).execute(null,null);
    verify(importer).importSportsDbDayEvents(any(LocalDate.class),eq("Soccer"),isNull());
    verifyNoMoreInteractions(importer);
  }
  @Test void restartTmdbWhenSportsAlreadyPresent() throws Exception {
    var settings = new ContentImportBatchProperties();
    settings.setResumeTmdb(true);
    settings.setDailySoccerOnly(true);
    var repo = mock(com.team6.moduply.content.repository.ContentRepository.class);
    when(repo.count()).thenReturn(12L);
    var launcher = mock(org.springframework.batch.core.launch.JobLauncher.class);
    var tmdb = mock(Job.class);
    new ContentImportStartupRunner(launcher,tmdb,mock(Job.class),settings,repo).run();
    verify(launcher).run(eq(tmdb),argThat(p -> "INITIAL".equals(p.getString("importMode"))
        && "default".equals(p.getString("initialRunKey"))));
    verifyNoMoreInteractions(launcher);
  }
}
