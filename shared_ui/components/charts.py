"""Reusable Recharts dashboard cards styled with a brushed metallic titanium card UI and flat vibrant segments."""

import reflex as rx

VIBRANT_CHART_COLORS: tuple[str, ...] = (
    "#00C885",
    "#0084E8",
    "#7C3AED",
    "#EA7C00",
    "#E11D48",
    "#EAB308",
)


def _cell_color(idx: rx.Var[int]) -> rx.Var[str]:
    """Map datum index to the flat vibrant color palette."""
    mod = idx % len(VIBRANT_CHART_COLORS)
    expr: rx.Var[str] | str = VIBRANT_CHART_COLORS[-1]
    for i in range(len(VIBRANT_CHART_COLORS) - 2, -1, -1):
        expr = rx.cond(mod == i, VIBRANT_CHART_COLORS[i], expr)
    return expr


def _gunmetal_tooltip() -> rx.Component:
    """Dark steel gradient Recharts tooltip with compact high-contrast text."""
    return rx.recharts.tooltip(
        content_style={
            "background": "linear-gradient(180deg, #2D3748 0%, #1E242B 100%)",
            "border": "1px solid #64748B",
            "borderRadius": "10px",
            "color": "#F8FAFC",
            "fontSize": "11px",
            "lineHeight": "1.35",
            "padding": "6px 10px",
            "boxShadow": "0 8px 20px -4px rgba(15, 23, 42, 0.35)",
        },
        item_style={"color": "#F8FAFC", "fontSize": "11px", "padding": "1px 0"},
        label_style={"color": "#E2E8F0", "fontSize": "11px", "fontWeight": "600", "marginBottom": "2px"},
        cursor={"fill": "rgba(71, 85, 105, 0.08)"},
    )


def _titanium_chart_card(content: rx.Component) -> rx.Component:
    """Wrap chart content in a brushed metallic silver/titanium container card."""
    return rx.box(
        content,
        border_radius="4px",
        padding="1.5em",
        background="linear-gradient(145deg, #EAEFF5 0%, #D9E0E8 50%, #E3E8EF 100%)",
        border_top="1px solid #F8FAFC",
        border_left="1px solid #F8FAFC",
        border_bottom="1px solid #B8C2CE",
        border_right="1px solid #B8C2CE",
        box_shadow="0 10px 25px -5px rgba(30, 36, 43, 0.12)",
        width="100%",
    )


def bar_chart_card(
    title: str | rx.Var[str],
    data: rx.Var[list],
    x_key: str,
    y_key: str,
    height: int = 250,
    fill: str = "#00C885",
    soft: bool = False,
) -> rx.Component:
    """Brushed titanium bar chart card with flat vibrant bars and rounded tops."""
    inner = rx.vstack(
        rx.text(title, weight="bold", size="2" if soft else "3", color="#1E242B"),
        rx.recharts.bar_chart(
            rx.recharts.bar(
                rx.foreach(
                    data,
                    lambda _row, idx: rx.recharts.cell(fill=_cell_color(idx)),
                ),
                data_key=y_key,
                fill=fill,
                radius=[6, 6, 0, 0],
                max_bar_size=56,
            ),
            rx.recharts.x_axis(
                data_key=x_key,
                axis_line=False,
                tick_line=False,
                interval=0,
                stroke="#475569",
                tick={"fill": "#475569", "fontSize": 11},
            ),
            rx.recharts.y_axis(
                axis_line=False,
                tick_line=False,
                stroke="#475569",
                tick={"fill": "#475569", "fontSize": 11},
            ),
            rx.recharts.cartesian_grid(
                vertical=False,
                stroke="#BDC7D4",
                stroke_dasharray="3 3",
            ),
            _gunmetal_tooltip(),
            data=data,
            width="100%",
            height=height,
        ),
        spacing="2",
        width="100%",
    )
    return _titanium_chart_card(inner)


def pie_chart_card(
    title: str | rx.Var[str],
    data: rx.Var[list],
    name_key: str = "name",
    value_key: str = "value",
    height: int = 250,
    fill: str = "#00C885",
) -> rx.Component:
    """Brushed titanium donut chart card with flat vibrant segments and safe margins."""
    inner = rx.vstack(
        rx.text(title, weight="bold", size="3", color="#1E242B"),
        rx.recharts.pie_chart(
            rx.recharts.pie(
                rx.foreach(
                    data,
                    lambda _row, idx: rx.recharts.cell(fill=_cell_color(idx)),
                ),
                data=data,
                data_key=value_key,
                name_key=name_key,
                cx="50%",
                cy="50%",
                inner_radius="52%",
                outer_radius="72%",
                padding_angle=4,
                custom_attrs={"cornerRadius": 6},
                fill=fill,
                stroke="none",
                label={"fontSize": 11, "fill": "#475569"},
            ),
            rx.recharts.legend(
                icon_type="circle",
                icon_size=9,
                vertical_align="bottom",
                align="center",
                style={"color": "#475569", "fontSize": "11px"},
            ),
            _gunmetal_tooltip(),
            margin={"top": 20, "right": 20, "left": 20, "bottom": 5},
            width="100%",
            height=height,
        ),
        spacing="2",
        width="100%",
    )
    return _titanium_chart_card(inner)
