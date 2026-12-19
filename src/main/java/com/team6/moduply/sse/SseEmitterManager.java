package com.team6.moduply.sse;

import com.team6.moduply.notification.dto.NotificationDto;
import java.io.IOException;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.util.DisconnectedClientHelper;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

@Slf4j
@Component
@RequiredArgsConstructor
public class SseEmitterManager {

  private static final long TIMEOUT = 60 * 60 * 1000L; // 1시간
  private final Map<UUID, SseEmitter> emitters = new ConcurrentHashMap<>();
  private final SseMissedNotificationSender missedNotificationSender;

  public SseEmitter connect(UUID userId, String lastEventId) {
    SseEmitter emitter = new SseEmitter(TIMEOUT);

    emitter.onCompletion(() -> {
      log.info("[SSE] 연결 종료 - userId: {}", userId);
      emitters.remove(userId, emitter);
    });

    emitter.onTimeout(() -> {
      log.info("[SSE] 연결 타임아웃 - userId: {}", userId);
      emitters.remove(userId, emitter);
    });

    emitter.onError(e -> handleFailure(userId, emitter, "연결", e));

    emitters.put(userId, emitter);

    // 연결 직후 더미 이벤트 전송 (503 방지)
    try {
      emitter.send(SseEmitter.event()
          .name("connect")
          .data("connected"));
    } catch (IOException | IllegalStateException e) {
      handleFailure(userId, emitter, "초기 이벤트", e);
      return emitter;
    }

    try {
      missedNotificationSender.send(userId, lastEventId, emitter);
    } catch (IOException e) {
      handleFailure(userId, emitter, "유실 알림 재전송", e);
    }
    return emitter;
  }

  public void send(UUID userId, Object data) {
    SseEmitter emitter = emitters.get(userId);
    if (emitter == null) {
      return;
    }
    try {
      SseEmitter.SseEventBuilder event = SseEmitter.event()
          .name("notifications")
          .data(data);

      // NotificationDto인 경우 id 설정
      if (data instanceof NotificationDto dto) {
        event.id(dto.createdAt() + ":" + dto.id());
      }

      emitter.send(event);
    } catch (IOException | IllegalStateException e) {
      handleFailure(userId, emitter, "알림 전송", e);
    }
  }

  @Scheduled(fixedDelay = 30000) // 30초마다
  public void sendHeartbeat() {
    if (emitters.isEmpty()) {
      return;
    }
    log.debug("[SSE] Heartbeat 전송 - 연결 수: {}", emitters.size());
    emitters.forEach((userId, emitter) -> {
      try {
        emitter.send(SseEmitter.event()
            .name("heartbeat")
            .data("ping"));
      } catch (IOException | IllegalStateException e) {
        handleFailure(userId, emitter, "하트비트", e);
      }
    });
  }

  // 송신 실패와 컨테이너 onError가 같은 연결에 대해 호출될 수 있다.
  // IOException 발생 시 요청 종료는 서블릿 컨테이너와 Spring MVC가 담당한다.
  private void handleFailure(UUID userId, SseEmitter emitter, String operation, Throwable error) {
    if (!emitters.remove(userId, emitter)) {
      return;
    }
    if (DisconnectedClientHelper.isClientDisconnectedException(error)) {
      log.debug("[SSE] 클라이언트 연결 종료 - operation={}, userId={}", operation, userId);
      return;
    }
    log.error("[SSE] 처리 실패 - operation={}, userId={}", operation, userId, error);
  }
}
