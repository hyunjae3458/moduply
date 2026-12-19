package com.team6.moduply.common.error;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.team6.moduply.common.config.WebEntryController;
import org.junit.jupiter.api.Test;
import org.springframework.context.annotation.Configuration;
import org.springframework.mock.web.MockServletContext;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.context.support.AnnotationConfigWebApplicationContext;
import org.springframework.web.servlet.config.annotation.EnableWebMvc;
import org.springframework.web.servlet.config.annotation.ResourceHandlerRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

class PublicPortMvcTest {
  @Configuration
  @EnableWebMvc
  static class PublicMvc implements WebMvcConfigurer {
    @Override
    public void addResourceHandlers(ResourceHandlerRegistry registry) {
      registry.addResourceHandler("/**").addResourceLocations("classpath:/static/");
    }
  }

  @Test
  void missingMetricsOnPublicPortReturnNotFound() throws Exception {
    try (var context = new AnnotationConfigWebApplicationContext()) {
      context.setServletContext(new MockServletContext());
      context.register(PublicMvc.class, GlobalExceptionHandler.class, WebEntryController.class);
      context.refresh();
      var mvc = MockMvcBuilders.webAppContextSetup(context).build();
      mvc.perform(get("/ready")).andExpect(status().isOk());
      mvc.perform(get("/actuator/prometheus")).andExpect(status().isNotFound());
      mvc.perform(get("/assets/missing.js")).andExpect(status().isNotFound());
    }
  }
}
