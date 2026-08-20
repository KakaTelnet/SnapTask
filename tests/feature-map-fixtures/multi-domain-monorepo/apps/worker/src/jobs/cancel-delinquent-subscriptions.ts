import { cancelSubscription } from "../../../../packages/billing/src/subscriptions/cancel";

// FM-MONO-CANCEL-WORKER
export function cancelDelinquentSubscriptions(ids: string[]) {
  return ids.map((id) => cancelSubscription(id, "scheduled-job"));
}
