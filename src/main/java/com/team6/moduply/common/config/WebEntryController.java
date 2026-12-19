package com.team6.moduply.common.config;

import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ResponseBody;

@Controller
public class WebEntryController {
  @GetMapping("/ready")
  @ResponseBody
  public String ready() {
    return "ok";
  }

  @GetMapping({"/sign-in", "/sign-up", "/contents", "/playlists", "/profiles",
      "/contents/{id}", "/playlists/{id}", "/profiles/{id}"})
  public String webEntry() {
    return "forward:/index.html";
  }
}
