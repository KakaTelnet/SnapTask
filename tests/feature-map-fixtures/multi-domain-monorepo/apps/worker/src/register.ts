import { cancelDelinquentSubscriptions } from "./jobs/cancel-delinquent-subscriptions";
import { referralHandlers } from "./referrals/handler-map";

type Registration = { kind: "schedule" | "event"; key: string; handler: Function };

// FM-MONO-SCHEDULED
export const registrations: Registration[] = [
  { kind: "schedule", key: "0 2 * * *", handler: cancelDelinquentSubscriptions },
  // FM-MONO-REFERRAL
  { kind: "event", key: "referral.qualified", handler: referralHandlers["referral.qualified"] }
];
