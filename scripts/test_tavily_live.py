
from app.config import settings
from app.schemas.claims import Claim
from app.services.retrieve import retrieve_claim_evidence
from app.services.tavily_search import (
    tavily_search,
    TavilySearchError,
)


def main():

    print("\nFRESHCHECK - LIVE TAVILY INTEGRATION TEST")
    print("-" * 45)

    if not settings.tavily_api_key:
        print("ERROR: Tavily API key is missing from .env")
        return

    print("API key configuration: Found")
    print("Connecting to Tavily...")

    claim_text = (
        "Microsoft's current chief executive officer"
    )

    claim = Claim(
        claim_id="C-LIVE-1",
        original_span=claim_text,
        start_char=0,
        end_char=len(claim_text),
        normalized_claim=claim_text,
        subject="Microsoft",
        relation="has current chief executive officer",
        object="Person",
        claim_type="organization_leadership",
        qualifiers=["current"],
    )

    try:

        results = retrieve_claim_evidence(
            claims=[claim],
            search_function=tavily_search,
            max_results=3,
        )

        result = results[0]

        print("\nRetrieval status:", result.retrieval_status)
        print("Search query:", result.query)
        print("Evidence records:", len(result.evidence))

        for index, evidence in enumerate(
            result.evidence,
            start=1
        ):

            print(f"\nEvidence {index}")
            print("Title:", evidence.source_title)
            print("URL:", evidence.source_url)
            print("Snippet:", evidence.snippet[:300])

            print(
                "Published:",
                evidence.published_at.isoformat()
                if evidence.published_at else "Not provided"
            )

            print(
                "Retrieved:",
                evidence.retrieved_at.isoformat()
            )

            print("Claim ID:", evidence.claim_id)

        if result.retrieval_status == "success":
            print("\nSUCCESS: Live retrieval is working.")

        elif result.retrieval_status == "no_results":
            print(
                "\nCONNECTED: Tavily responded, "
                "but no usable results were returned."
            )

        else:
            print("\nRetrieval error:", result.error_message)

    except TavilySearchError as exc:
        print("\nTAVILY ERROR:", exc)

    except Exception as exc:
        print("\nUNEXPECTED ERROR:", exc)


if __name__ == "__main__":
    main()
