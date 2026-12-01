# WebSockets

## Authentication and connection lifecycle

- The notifications WebSocket endpoint authenticates a user-audience access
  token before passing the socket to `InMemoryConnectionManager.handle_connection()`.
  Failed authentication closes the socket with `WS_1008_POLICY_VIOLATION`.
- `shared/websockets/manager.py` exposes the process-local, in-memory manager
  as a module singleton. The manager is injected as described in
  [notification delivery](events_and_notifications.md#notification-service-and-delivery).
- `handle_connection()` accepts and registers each socket independently. The
  manager tracks connections by user and by socket, using an async lock for
  connection-map updates and a per-socket send lock for outbound writes.
- The manager owns each socket's receive loop, heartbeat task, and cleanup.
  Cleanup is safe to repeat, removes only that socket, and cancels its heartbeat
  task. Disconnecting one socket leaves a user's other connections active.
- `send_to_user()` sends to every active socket for a user and returns `True`
  if at least one send succeeds. `broadcast()` sends to every active socket.
  A failed send closes and removes only the affected socket. Unexpected receive
  or heartbeat errors close the socket with `WS_1011_INTERNAL_ERROR`.

## Message contract

- The server sends `{"type": "ping"}` every 30 seconds. Clients respond with
  `{"type": "pong"}`, which refreshes that socket's heartbeat timestamp. After
  90 seconds without a pong, the manager closes and removes the stale socket.
- Incoming `{"type": "ack"}` messages are no-ops. Other messages, including ones
  without a supported `type`, receive
  `{"type": "error", "payload": {"message": "Unsupported message type"}}`.

## Multi-worker routing

The in-memory manager is the current MVP setup. In a multi-worker deployment
(for example, Gunicorn with Uvicorn workers), a socket remains local to the
worker that accepted it. Redis or Kafka must route application messages
between workers. Neither broker stores or transfers sockets; the worker that
owns a recipient's socket sends to it.

Redis Pub/Sub provides lightweight, low-latency transient routing without
persistence or replay. Kafka supports durable delivery, buffering, replay, and
independent consumers, so retained events can be processed after worker
recovery. Kafka adds operational complexity for transient routing, and its
consumer design must ensure that events reach the worker owning each target
connection.
