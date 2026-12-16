"""Reusable Recharts cards styled for the framework palette."""

import reflex as rx


def bar_chart_card(
    title: str | rx.Var[str],
    data: rx.Var[list],
    x_key: str,
    y_key: str,
    height: int = 250,
    fill: str = "#2563eb",
    soft: bool = False,
) -> rx.Component:
    """Themed bar chart wrapped in a frosted panel or soft inner box."""
    inner = rx.vstack(
        rx.text(title, weight="bold", size="2" if soft else "3", color="#0f172a"),
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key=y_key, fill=fill, radius=[2, 2, 0, 0]),
            rx.recharts.x_axis(data_key=x_key),
            rx.recharts.y_axis(),
            rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke="#dbe3ee"),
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
    fill: str = "#2563eb",
) -> rx.Component:
    """Themed donut/pie chart wrapped in a frosted panel."""
    return rx.box(
        rx.vstack(
            rx.text(title, weight="bold", size="3", color="#0f172a"),
            rx.recharts.pie_chart(
                rx.recharts.pie(
                    data=data,
                    data_key=value_key,
                    name_key=name_key,
                    cx="50%",
                    cy="50%",
                    inner_radius=55,
                    outer_radius=90,
                    fill=fill,
                    label=True,
                ),
                rx.recharts.graphing_tooltip(),
                width="100%",
                height=height,
            ),
            spacing="2",
            width="100%",
        ),
        class_name="clean-panel",
    )
