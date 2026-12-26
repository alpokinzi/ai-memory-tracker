"""Plotly chart builders sharing one visual system.

Rules: colour follows the entity (config.COLORS), one unit per axis (no dual
axes), light gridlines, unified hover. Backgrounds are transparent so charts
follow Streamlit's light/dark theme.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .config import COLORS, STAGE_COLORS

_FALLBACK = ["#2a78d6", "#eb6834", "#1baf7a", "#e34948", "#4a3aa7", "#eda100", "#008300", "#b04e8c"]


def color_for(name: str, i: int = 0) -> str:
    return COLORS.get(name) or STAGE_COLORS.get(name) or _FALLBACK[i % len(_FALLBACK)]


def style(fig: go.Figure, title: str | None = None, y_title: str | None = None,
          height: int = 420, legend: bool = True) -> go.Figure:
    # room for the title plus one legend row per ~6 entries
    n = sum(1 for t in fig.data if t.showlegend is not False)
    rows = max(1, -(-n // 6)) if legend else 0
    top = (34 if title else 0) + (8 + 22 * rows if legend else 6)
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", y=1, yanchor="top", yref="container",
                   pad=dict(t=6, l=4), font=dict(size=15)) if title else None,
        height=height, margin=dict(l=8, r=8, t=top, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified", showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, title=None),
        font=dict(family="Inter, Helvetica, Arial, sans-serif"),
    )
    fig.update_xaxes(showgrid=False, linecolor="rgba(128,128,128,.35)")
    fig.update_yaxes(title=y_title, gridcolor="rgba(128,128,128,.18)", zeroline=False)
    return fig


def _log_ticks(lo: float, hi: float) -> list[float]:
    """1-2-5 tick values spanning [lo, hi] for a readable log axis."""
    import math
    ticks = []
    for e in range(math.floor(math.log10(max(lo, 1e-9))) - 1, math.ceil(math.log10(max(hi, 1e-9))) + 1):
        ticks += [m * 10 ** e for m in (1, 2, 5)]
    inside = [t for t in ticks if lo <= t <= hi]
    return inside if len(inside) >= 3 else [t for t in ticks if lo / 3 <= t <= hi * 3]


def log_axis(fig: go.Figure, values: pd.Series) -> go.Figure:
    """Log y-axis with clean 1-2-5 tick labels instead of Plotly's crowded minor digits."""
    v = pd.Series(values).dropna()
    v = v[v > 0]
    tv = _log_ticks(v.min(), v.max()) if len(v) else None
    return fig.update_yaxes(type="log", tickvals=tv, ticktext=[f"{t:,.10g}" for t in tv] if tv else None)


def line(df: pd.DataFrame, title: str | None = None, y_title: str | None = None,
         hover_format: str = ",.2f", log_y: bool = False, baseline: float | None = None,
         height: int = 420, y_format: str | None = None) -> go.Figure:
    fig = go.Figure()
    for i, c in enumerate(df.columns):
        s = df[c].dropna()
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=str(c), mode="lines",
                                 line=dict(width=2, color=color_for(str(c), i)),
                                 hovertemplate=f"%{{y:{hover_format}}}"))
    if baseline is not None:
        fig.add_hline(y=baseline, line=dict(color="rgba(128,128,128,.5)", width=1, dash="dot"))
    if log_y:
        log_axis(fig, df.stack())
    if y_format:
        fig.update_yaxes(tickformat=y_format)
    return style(fig, title, y_title, height)


def bars(s: pd.Series, title: str | None = None, suffix: str = "", hover_format: str = ",.1f",
         color=None, horizontal: bool = True, height: int = 320) -> go.Figure:
    color = color or [color_for(str(k), i) for i, k in enumerate(s.index)]
    text = [f"{v:{hover_format}}{suffix}" for v in s.values]
    if horizontal:
        tr = go.Bar(x=s.values, y=[str(i) for i in s.index], orientation="h", marker_color=color,
                    text=text, textposition="outside", hovertemplate=f"%{{x:{hover_format}}}{suffix}<extra></extra>")
    else:
        tr = go.Bar(x=[str(i) for i in s.index], y=s.values, marker_color=color, text=text,
                    textposition="outside", hovertemplate=f"%{{y:{hover_format}}}{suffix}<extra></extra>")
    fig = style(go.Figure(tr), title, None, height, legend=False)
    fig.update_layout(hovermode="closest")
    if horizontal:
        fig.update_xaxes(visible=False, range=[0, max(s.max(), 0) * 1.18 or 1])
        fig.update_yaxes(showgrid=False)
    return fig


def stacked_share(df: pd.DataFrame, x: str, group: str, y: str, title: str | None = None,
                  order: list[str] | None = None, height: int = 420) -> go.Figure:
    """100% stacked bars, e.g. market share by quarter."""
    order = order or list(df.groupby(group)[y].mean().sort_values(ascending=False).index)
    fig = go.Figure()
    for i, g in enumerate(order):
        d = df[df[group] == g]
        fig.add_trace(go.Bar(x=d[x], y=d[y], name=g, marker_color=color_for(g, i),
                             hovertemplate=f"{g}: %{{y:.1f}}%<extra></extra>"))
    fig.update_layout(barmode="stack")
    fig = style(fig, title, "%", height)
    fig.update_yaxes(range=[0, 100])
    return fig


def heatmap(m: pd.DataFrame, title: str | None = None, zmin: float = -1, zmax: float = 1,
            height: int = 420) -> go.Figure:
    fig = go.Figure(go.Heatmap(z=m.values, x=list(m.columns), y=list(m.index), zmin=zmin, zmax=zmax,
                               colorscale="RdBu", reversescale=True, text=m.round(2).values,
                               texttemplate="%{text}", hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>"))
    fig = style(fig, title, None, height, legend=False)
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(autorange="reversed")
    return fig


def add_events(fig: go.Figure, events: pd.DataFrame, start: pd.Timestamp | None = None) -> go.Figure:
    """Triangle markers along the bottom of a time-series chart; hover shows the event."""
    ev = events if start is None else events[events["date"] >= start]
    if ev.empty:
        return fig
    fig.add_trace(go.Scatter(
        x=ev["date"], y=[0] * len(ev), yaxis="y2", mode="markers", name="Events",
        marker=dict(symbol="triangle-up", size=11, color="#e34948", line=dict(width=1, color="white")),
        text=ev["event"], hovertemplate="%{x|%d %b %Y}: %{text}<extra></extra>", showlegend=False,
    ))
    fig.update_layout(yaxis2=dict(overlaying="y", range=[0, 1], visible=False, fixedrange=True))
    return fig
