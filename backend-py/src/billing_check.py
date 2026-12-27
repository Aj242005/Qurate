"""Read-only product and quote checks. No customer, checkout or charge is created."""
import sys

from dotenv import load_dotenv
from fastapi import HTTPException
from standardwebhooks import Webhook

from src.dodo import Config, Dodo


def check(config):
    if config.mode == "disabled":
        print("Free beta is active. Dodo credentials and checkout have not been verified.")
        return 2
    try:
        Webhook(config.webhook_key)
    except (ValueError, TypeError):
        print("The webhook signing key format is invalid.")
        return 1
    provider = Dodo(config)
    try:
        provider.check_product()
        print(f"Monthly Pro product verified in {config.mode}.")
        for country, currency in (("US", "USD"), ("IN", "INR"), ("GB", "GBP"), ("JP", "JPY")):
            quote = provider.preview(country, fresh=True)
            if quote["currency"] != currency:
                print(f"Unexpected currency for {country}. Check Adaptive Currency and localized prices.")
                return 1
            print(f"{country} {currency} {quote['amount_minor']} minor units before tax.")
    except HTTPException:
        print("Could not validate Dodo. Check the environment, API access and pricing rules.")
        return 1
    print("Catalog and quote checks passed. A signed event from a test purchase is still required.")
    return 0


if __name__ == "__main__":
    load_dotenv()
    try:
        sys.exit(check(Config.load()))
    except RuntimeError as exc:
        print(str(exc))
        sys.exit(1)
