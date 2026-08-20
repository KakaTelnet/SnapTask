import { DomainEvent, publish } from "../../../shared/src/events";

// FM-MONO-CANCEL
export function cancelSubscription(
  subscriptionId: string,
  channel: "web" | "scheduled-job"
): DomainEvent {
  const event: DomainEvent = {
    type: "subscription.cancelled",
    subjectId: subscriptionId,
    channel
  };
  publish(event);
  return event;
}
