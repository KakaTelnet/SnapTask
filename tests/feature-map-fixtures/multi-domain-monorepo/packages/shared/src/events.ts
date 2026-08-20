// FM-MONO-EVENT
export type DomainEvent = {
  type: "subscription.cancelled" | "referral.qualified";
  subjectId: string;
  channel?: "web" | "scheduled-job";
};

const published: DomainEvent[] = [];

export function publish(event: DomainEvent): void {
  published.push(event);
}
