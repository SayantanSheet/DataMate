"""The web API with scripted answers instead of Groq, for the browser check and for trying the page
without quota. Nothing is kept: no database, uploads in a temporary folder.

    cd backend && python -m tests.fake_server
"""

import os
import tempfile
import time
from pathlib import Path

import uvicorn
from langgraph.checkpoint.memory import InMemorySaver

from datamate.agent import Agent
from datamate.api.app import create_app
from datamate.config import load_settings
from datamate.llm import RateLimitError, TokenMeter
from datamate.store import MemoryStore

G = "result = {}.groupby('Region', as_index=False)['Sales'].sum().sort_values('Sales', ascending=False)"
CHART = {"type": "bar", "x": "Region", "y": "Sales", "color": None}
IN_2017 = "df[df['Order Date'].dt.year == 2017]"
# words of the question -> replies for the code step (one per try) and the answer step
SCRIPT = [
    ("limit", None, None),
    ("weather", None, "This file has no weather data."),
    ("month by month", ["d = df[df['Order Date'].dt.year == 2025]\n"
                        "result = d.groupby(d['Order Date'].dt.strftime('%Y-%m'))['Revenue (INR)'].sum().reset_index()"],
     {"answer": "Revenue in 2025 was lowest in February and highest in October.",
      "chart": {"type": "line", "x": "Order Date", "y": "Revenue (INR)", "color": None}}),
    ("html", ["result = df.groupby('Note', as_index=False)['Sales'].sum()"],
     {"answer": "<b>bold</b> <img src=x onerror=\"document.title='HACKED'\"> has 391,721.90; plain has the most.", "chart": {**CHART, "x": "Note"}}),
    ("retry", ["result = df['Nope'].sum()", "result = df['Sales'].sum()"], {"answer": "Total sales are 1,842,560.32."}),
    ("consumer", ["result = df.loc[df['Segment'] == 'Consumer', 'Sales'].sum()"], {"answer": "The Consumer segment is done."}),
    ("हर", [G.format("df")], {"answer": "East में सबसे ज़्यादा बिक्री हुई: 1,117,102.50।", "chart": CHART}),
    ("কোন", [G.format("df")], {"answer": "East-এ সবচেয়ে বেশি বিক্রি হয়েছে।", "chart": CHART}),
    ("2017", [G.format(IN_2017)], {"answer": "East sold the most in 2017.", "chart": CHART}),
    ("", [G.format("df")], {"answer": "East sold the most.", "chart": CHART}),
]


class Scripted:
    def __init__(self, delay: float = 0.5) -> None:
        self.meter, self.sleep, self.delay = TokenMeter(), time.sleep, delay

    def ask(self, messages, **kw):
        time.sleep(self.delay)
        asked = messages[1]["content"].rsplit("Question: ", 1)[-1].split("\n")[0].lower()
        _, codes, answer = next(x for x in SCRIPT if x[0] in asked)
        if codes is None and answer is None:
            raise RateLimitError("limit", 840.0)
        if "wait" in asked and "You explain" not in messages[0]["content"]:
            self.sleep(5)                                       # like the real client before a full minute
        self.meter.add("fake-model", 1200, 90)
        if "You explain the result" in messages[0]["content"]:
            return answer, "fake-model", False
        if codes is None:
            return {"action": "cannot_answer", "message": answer}, "fake-model", False
        return {"action": "code", "code": codes[min(len(messages) // 2 - 1, len(codes) - 1)], "assumptions": ""}, "fake-model", False


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="datamate-fake-") as folder:
        app = create_app(lambda: Agent(Scripted(), MemoryStore(), checkpointer=InMemorySaver()), Path(folder),
                         origins=load_settings(Path(os.devnull)).web_origins)
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("DATAMATE_API_PORT") or 8210), log_level="warning")
