"""Recover missed Dodo events from authenticated provider reads. Run periodically."""
import argparse
import sys

from dotenv import load_dotenv
from fastapi import HTTPException
from pymongo.errors import PyMongoError

from src.billing import now
from src.dodo import Config


def reconcile(service, limit):
    if not service.enabled:
        print("Free beta is active. No subscriptions to reconcile.")
        return 2
    at = int(now().timestamp())
    # Prioritize the oldest check. Abandoned checkouts need no recurring reads.
    due = {"$and": [
        {"$or": [{"checked": {"$exists": False}}, {"checked": {"$lt": at - 3600}}]},
        {"$or": [
            {"status": "checkout", "session": {"$exists": True}, "started": {"$gte": at - 86400}},
            {"subscription": {"$exists": True}, "status": {"$in": [
                "active", "pending", "on_hold", "past_due", "paused", "disputed", "refunded"
            ]}},
        ]},
    ]}
    success = failed = 0
    for account in service.accounts.find(due, {"_id": 1, "ref": 1}).sort("checked", 1).limit(limit):
        try:
            service.sync(account["_id"])
            success += 1
        except (HTTPException, PyMongoError):
            failed += 1
        # Bound retries and let the next batch make progress even during outages.
        # Never change entitlements here. sync() owns those under the account lock.
        service.accounts.update_one(account, {"$max": {"checked": at}})
    print(f"Reconciled {success} account(s). {failed} check(s) failed.")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("Choose a limit between 1 and 1000")
    load_dotenv()
    if Config.load().mode == "disabled":
        print("Free beta is active. No subscriptions to reconcile.")
        return 2
    from src.main import billing
    return reconcile(billing, args.limit)


if __name__ == "__main__":
    sys.exit(main())
