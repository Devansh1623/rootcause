"""Ask the model to turn a question into one SQL query."""
from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, GEMINI_MODEL, TODAY

INSTRUCTIONS = f"""You write SQLite queries for an online store.

Tables:
- orders(order_id, customer_id, order_status, order_purchase_timestamp,
  order_delivered_customer_date, order_estimated_delivery_date)
- order_items(order_id, order_item_id, product_id, price, freight_value)
- products(product_id, category)

Rules:
- Write exactly one SELECT query and nothing else.
- Dates are text like '2018-05-21 14:30:00'.
- Today is {TODAY}. Work out "last month" and similar from that date.
- Revenue means SUM(order_items.price), leaving out orders whose
  order_status is 'canceled' or 'unavailable'.
- When the question names several periods, return one row for each period.
- customer_id is new for every order, so it does not identify a person. These
  tables cannot count customers or find repeat buyers.
- If the question cannot be answered from these tables, reply with exactly: CANNOT_ANSWER
"""


def question_to_sql(question: str) -> str:
    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=question,
        # temperature 0 asks for the most likely answer, not a creative one.
        config=types.GenerateContentConfig(system_instruction=INSTRUCTIONS, temperature=0),
    )
    return clean_sql(response.text or "")


def clean_sql(text: str) -> str:
    """Models often wrap SQL in ``` fences. Remove them."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith(("sql", "sqlite")):
            text = text.split("\n", 1)[-1]
    return text.strip()
