import { DomainEvent } from "../../shared/src/events";

function sendEmail(subjectId: string): string {
  return `email:${subjectId}`;
}
function sendWebhook(subjectId: string): string {
  return `webhook:${subjectId}`;
}

// FM-MONO-NOTIFY
export function onSubscriptionCancelled(event: DomainEvent): string[] {
  if (event.type !== "subscription.cancelled") return [];
  return [sendEmail(event.subjectId), sendWebhook(event.subjectId)];
}
