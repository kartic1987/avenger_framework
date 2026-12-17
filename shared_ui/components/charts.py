"""Reusable Recharts cards styled with brushed metallic bevel palettes."""

import reflex as rx

_METALLIC_PALETTES: list[tuple[str, str, str, str, str]] = [
    ("#c7e6e0", "#8cbeb3", "#a3d2cb", "#6da99c", "#3b8878"),  # Sage-Aqua Teal
    ("#c8d9e8", "#8da7be", "#a3b6cf", "#6d89a6", "#43678b"),  # Slate-Steel Blue
    ("#ebd1d3", "#bc8c93", "#cfa1a3", "#a46b73", "#844851"),  # Dusty Rose-Mauve
    ("#f0dec0", "#bfa06f", "#d2b580", "#ab8956", "#86673a"),  # Champagne Gold
    ("#dcdae8", "#9b97b4", "#b1adc8", "#827d9e", "#5f5b7b"),  # Pewter Lavender
    ("#cfe5ec", "#76a6b5", "#8fbcc9", "#5d8b9b", "#3d6978"),  # Brushed Cyan-Steel
]


def _metallic_gradient_defs(prefix: str, diagonal: bool = False) -> rx.Component:
    """Build SVG linearGradient definitions for beveled metallic chart fills."""
    x2 = "1"
    y2 = "1" if diagonal else "0"
    grads = [
        rx.el.svg.linear_gradient(
            rx.el.svg.stop(offset="0%", stop_color=stops[0]),
            rx.el.svg.stop(offset="16%", stop_color=stops[1]),
            rx.el.svg.stop(offset="76%", stop_color=stops[2]),
            rx.el.svg.stop(offset="91%", stop_color=stops[3]),
            rx.el.svg.stop(offset="100%", stop_color=stops[4]),
            id=f"{prefix}{idx}",
            x1="0",
            y1="0",
            x2=x2,
            y2=y2,
        )
        for idx, stops in enumerate(_METALLIC_PALETTES)
    ]
    return rx.el.svg.defs(*grads)


def _cell_gradient_url(idx: rx.Var[int], prefix: str) -> rx.Var[str]:
    """Map bar/slice index to one of the six metallic gradient IDs."""
    mod = idx % len(_METALLIC_PALETTES)
    expr: rx.Var[str] | str = f"url(#{prefix}5)"
    for i in range(len(_METALLIC_PALETTES) - 2, -1, -1):
        expr = rx.cond(mod == i, f"url(#{prefix}{i})", expr)
    return expr


def bar_chart_card(
    title: str | rx.Var[str],
    data: rx.Var[list],
    x_key: str,
    y_key: str,
    height: int = 250,
    fill: str = "#3b8878",
    soft: bool = False,
) -> rx.Component:
    """Square-top beveled metallic column chart wrapped in a metallic panel."""
    inner = rx.vstack(
        rx.text(title, weight="bold", size="2" if soft else "3", color="#0f172a"),
        rx.recharts.bar_chart(
            _metallic_gradient_defs("barMetal", diagonal=False),
            rx.recharts.bar(
                rx.foreach(
                    data,
                    lambda _row, idx: rx.recharts.cell(fill=_cell_gradient_url(idx, "barMetal")),
                ),
                data_key=y_key,
                fill=fill,
                radius=[0, 0, 0, 0],
                max_bar_size=56,
                stroke="rgba(15, 23, 42, 0.16)",
                stroke_width=1,
            ),
            rx.recharts.x_axis(data_key=x_key, stroke="#64748b"),
            rx.recharts.y_axis(stroke="#64748b"),
            rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke="#cfd8e3"),
            rx.recharts.graphing_tooltip(),
            data=data,
            width="100%",
            height=height,
        ),
        spacing="2",
        width="100%",
    )
    return rx.box(inner, class_name="clean-soft-box" if soft else "clean-panel")


def pie_chart_card(
    title: str | rx.Var[str],
    data: rx.Var[list],
    name_key: str = "name",
    value_key: str = "value",
    height: int = 250,
    fill: str = "#3b8878",
) -> rx.Component:
    """Beveled metallic donut chart matched with the column chart palette."""
    return rx.box(
        rx.vstack(
            rx.text(title, weight="bold", size="3", color="#0f172a"),
            rx.recharts.pie_chart(
                _metallic_gradient_defs("pieMetal", diagonal=True),
                rx.recharts.pie(
                    rx.foreach(
                        data,
                        lambda _row, idx: rx.recharts.cell(fill=_cell_gradient_url(idx, "pieMetal")),
                    ),
                    data=data,
                    data_key=value_key,
                    name_key=name_key,
                    cx="50%",
                    cy="48%",
                    inner_radius=50,
                    outer_radius=82,
                    padding_angle=3,
                    fill=fill,
                    stroke="#eef2f6",
                    label=True,
                ),
                rx.recharts.legend(icon_type="square", icon_size=10, vertical_align="bottom", align="center"),
                rx.recharts.graphing_tooltip(),
                width="100%",
                height=height,
            ),
            spacing="2",
            width="100%",
        ),
        class_name="clean-panel",
    )
