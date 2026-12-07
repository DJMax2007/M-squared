import os
import json
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

path = Path(__file__).parent / "categories.json"
priority_path = Path(__file__).parent / "priorities.json"
examples_path = Path(__file__).parent / "examples.json"

with open(path, "r") as file:
    categories = json.load(file)

with open(priority_path, "r") as file:
    priorities = json.load(file)

with open(examples_path, "r") as file:
    examples = json.load(file)


def analyze_feedback(issue_type, description):

    prompt = f"""
    You are a customer feedback analyst for FormX.

    Available categories and subcategories:
    {json.dumps(categories, indent=4)}

    Available priority levels and definitions:
    {json.dumps(priorities, indent=4)}

    Examples of correctly classified feedback:
    {json.dumps(examples, indent=4)}

    Analyze the following customer feedback:

    Selected issue type: {issue_type}
    Description: {description}

    Instructions:
    1. Select a category from the available categories.
    2. Select a subcategory belonging to that category.
    3. Determine the appropriate priority.
    4. Explain why that priority was selected.
    5. Generate a short summary.
    6. Draft a professional response for administrator review.

    Suggested response rules:
    1. Acknowledge the customer's feedback.
    2. Express empathy when appropriate.
    3. Do not request additional information.
    4. DO NOT CLAIM ANY ACTION HAS BEEN OR BEING TAKEN.
    5. Do not promise future actions, refunds or resolutions.
    6. Do not invent company policies or procedures.
    7. Keep the response professional and concise.

    Do not assume financial impact based solely on the
    type of complaint.

    A duplicate charge with no stated amount or significant
    financial consequences should be classified as medium.

    Only classify financial complaints as high when the
    description provides evidence of significant financial
    loss, hardship or major disruption (above $500).

    Ongoing unauthorized transactions or suspected account
    compromise should be classified as critical.

    The selected issue type is provided by the customer
    and may not accurately represent their feedback.

    Determine the category, subcategory and priority
    primarily from the description.

    Do not assume that complaints are always high priority
    or that compliments and suggestions are always low priority.

    When the selected issue type conflicts with the
    description, prioritize the actual content of the
    description.

    Return a JSON object containing:
    category, subcategory, priority, priority_reason,
    summary, suggested_response.
    """

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.0
        )
    )

    result = json.loads(response.text)

    if not validate_analysis(result):
        raise ValueError("Invalid AI classification")

    return result

def validate_analysis(result):

    if not isinstance(result, dict):
        return False

    category = result.get("category")
    subcategory = result.get("subcategory")
    priority = result.get("priority")

    if not isinstance(category, str):
        return False

    if category not in categories:
        return False

    if not isinstance(subcategory, str):
        return False

    if subcategory not in categories[category]:
        return False

    if not isinstance(priority, str):
        return False

    if priority not in priorities:
        return False

    required_fields = [
        "summary",
        "priority_reason",
        "suggested_response"
    ]

    for field in required_fields:
        value = result.get(field)

        if not isinstance(value, str):
            return False

        if not value.strip():
            return False

    return True

if __name__ == "__main__":

    result = analyze_feedback(
        "complaint",
        "I was charged twice for my order."
    )

    print(json.dumps(result, indent=4))