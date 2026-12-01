# Events and notifications

## Event contracts and publishing

- `shared/events/base.py` defines the `DomainEvent` dataclass with
  `event_id: UUID` and `occurred_at: datetime` in UTC.
- `shared/events/events.py` defines the event contracts, such as
  `UserRegisteredEvent` and `FriendRequestSentEvent`. Events are the only
  shared objects that cross the publisher/subscriber boundary. They must
  never contain ORM models or Pydantic schemas.
- `shared/events/bus.py` implements the singleton `EventBus` using an async
  `@subscribe` decorator pattern. `bus.publish(event)` fans out to registered
  handlers via `asyncio.gather`.
- A publishing service imports `bus` with `from app.shared.events.bus import bus`
  and its event class with `from app.shared.events.events import <EventClass>`,
  then calls `await bus.publish(event)`.
- Use the event bus only for notification triggers. Inter-module data flow
  uses the [client-to-facade pattern](architecture.md#inter-module-communication).

## Notification service and delivery

- `notifications_deps.py` wires `NotificationService` as a startup singleton.
  Its constructor calls `_setup_event_listeners()` once; that method registers
  the service's handler methods with `@event_bus.subscribe(EventClass)`.
- Inject `NotificationRepository`, `InMemoryConnectionManager` for WebSockets,
  `EmailClient`, and `TwilioSMSClient` into the service's constructor.
- Inject `UsersClient` for user lookups (such as email and phone number) and
  `CommunitiesClient` for community lookups (such as owner or member IDs).
  All cross-module lookups go through those clients under the
  [module import and boundary rules](architecture.md).
- Each handler converts `DomainEvent` data to pure Python types before calling
  its repository or delivery infrastructure, persists a notification row,
  broadcasts via `InMemoryConnectionManager`, and triggers email and SMS
  delivery as required by the event type.
