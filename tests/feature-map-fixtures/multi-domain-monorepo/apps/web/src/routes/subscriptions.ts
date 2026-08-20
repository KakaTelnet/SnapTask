import { requirePermission } from "../../../../packages/identity/src/authorization";
import { cancelSubscription } from "../../../../packages/billing/src/subscriptions/cancel";

// FM-MONO-CANCEL-WEB
export function cancelSubscriptionRoute(userId: string, subscriptionId: string) {
  requirePermission(userId, "subscription:cancel");
  return cancelSubscription(subscriptionId, "web");
}
