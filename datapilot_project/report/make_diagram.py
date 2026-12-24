"""Draw the system block diagram used in the report."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

fig, ax = plt.subplots(figsize=(10, 5.2))
ax.set_xlim(0, 100); ax.set_ylim(0, 52); ax.axis("off")
INK, BLUE, GREEN, AMBER, GREY = "#1f2937", "#dbeafe", "#dcfce7", "#fef3c7", "#f3f4f6"


def box(x, y, w, h, text, fc, bold=False, fs=9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.2", fc=fc, ec=INK, lw=1.1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", linespacing=1.3)


def arrow(x1, y1, x2, y2, text=None, rad=0.0, dy=1.6, dx=0):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.2, connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, text, ha="center", fontsize=7.5, color=INK, style="italic")


# user + UI
box(1, 38, 17, 10, "User\n(Streamlit chat UI)\nfile upload, questions,\ncode approval", GREY, fs=8.5)
# agent nodes (row)
xs = [24, 40, 56, 72]
labels = ["1. Profile\n(schema, types,\nmissing values)", "2. Plan\n(JSON plan,\nanswer type)", "3. Generate\ncode (pandas,\nmatplotlib)", "4. Approve\n(human in\nthe loop)"]
for x, t in zip(xs, labels):
    box(x, 36, 14, 12, t, BLUE, fs=8.5)
for a, b in zip(xs[:-1], xs[1:]):
    arrow(a + 14.3, 42, b - 0.3, 42)
arrow(18.3, 43, 23.7, 43)
# execute
box(72, 14, 14, 12, "5. Execute\nsandboxed\nsubprocess", AMBER, fs=8.5, bold=True)
arrow(83, 35.7, 83, 26.3)
# explain
box(40, 14, 14, 12, "6. Explain\nresult in\nplain language", BLUE, fs=8.5)
arrow(71.7, 20, 54.3, 20, "success", dy=1.5)
# reflect loop
arrow(74, 26.3, 62, 35.7, text="on error: feed code + error\nback to step 3 (≤ N retries)", dx=-17, dy=-1.5)
# answer
box(1, 14, 19, 12, "Answer\ntext + chart +\ncode + attempt log", GREEN, fs=8.5, bold=True)
arrow(39.7, 20, 20.3, 20)
arrow(10.5, 26.3, 10.5, 37.7)
# LLM + memory + sandbox
box(24, 2, 22, 8, "LLM (Anthropic or OpenAI-\ncompatible API)", GREY, fs=8)
box(50, 2, 18, 8, "Short-term memory\n(last 3 turns)", GREY, fs=8)
box(72, 2, 26, 8, "Limits: import allow-list, no I/O,\nno network, 20 s CPU, 3 GB RAM", GREY, fs=7.5)
ax.plot([35, 35], [10.3, 13.7], color=INK, lw=0.8, ls="--")
ax.plot([59, 59], [10.3, 13.7], color=INK, lw=0.8, ls="--")
ax.plot([85, 85], [10.3, 13.7], color=INK, lw=0.8, ls="--")
ax.text(50, 50.5, "DataPilot: LangGraph state machine", ha="center", fontsize=10, fontweight="bold", color=INK)
ax.add_patch(FancyBboxPatch((22.5, 12.2), 77, 37.6, boxstyle="round,pad=0.2,rounding_size=1.5", fc="none", ec="#6b7280", lw=1, ls=":"))
fig.savefig(__file__.replace("make_diagram.py", "architecture.png"), dpi=200, bbox_inches="tight", facecolor="white")
