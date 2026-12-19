package com.team6.moduply.common.error;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.team6.moduply.user.dto.UserCreateRequest;
import jakarta.validation.Valid;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.context.request.async.AsyncRequestTimeoutException;

@ExtendWith(OutputCaptureExtension.class)
class ObservationErrorTest {
  private final GlobalExceptionHandler handler = new GlobalExceptionHandler();

  @RestController
  static class Signup {
    @PostMapping("/signup")
    void signup(@Valid @RequestBody UserCreateRequest request) {}
  }

  @Test
  void validationKeepsRuleWithoutRejectedInput(CapturedOutput output) throws Exception {
    var mvc = MockMvcBuilders.standaloneSetup(new Signup()).setControllerAdvice(handler).build();
    var result = mvc.perform(post("/signup").contentType("application/json")
        .content("""
            {"name":"test","email":"fixture@example.invalid","password":"rejectedFixture"}
            """)).andExpect(status().isBadRequest()).andReturn();
    assertThat(output.getAll()).contains("password.Pattern").doesNotContain("rejectedFixture");
    assertThat(result.getResponse().getContentAsString()).contains("password")
        .doesNotContain("rejectedFixture");
  }

  @Test
  void onlyCommittedSseSkipsSecondResponse() {
    var request = new MockHttpServletRequest();
    request.setServletPath("/api/sse");
    var response = new MockHttpServletResponse();
    response.setContentType("text/event-stream;charset=UTF-8");
    var timeout = new AsyncRequestTimeoutException();
    assertThat(handler.handleAsyncTimeout(timeout, request, response).getStatusCode().value())
        .isEqualTo(500);
    response.setCommitted(true);
    assertThat(handler.handleAsyncTimeout(timeout, request, response)).isNull();
    assertThat(response.getStatus()).isEqualTo(200);
    request.setServletPath("/api/other");
    assertThat(handler.handleAsyncTimeout(timeout, request, response)).isNotNull();
  }
}
