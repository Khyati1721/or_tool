import math
import sqlite3
import pandas as pd
import streamlit as st

import plotly.express as px
import plotly.graph_objects as go

from ortools.sat.python import cp_model

from database import (
    init_database,
    list_projects,
    save_project,
    load_project,
    save_optimization,
    delete_project,
)

st.set_page_config(page_title="Construction Optimizer", layout="wide")

# Initialize SQLite database
init_database()

if "task_editor_version" not in st.session_state:
    st.session_state["task_editor_version"] = 0

st.title("Construction Project Optimizer")

# Sample construction activities and their cost/resource details
DEFAULT_TASKS = pd.DataFrame(
    [
        {
            "task": "Foundation",
            "predecessors": "",
            "standard_days": 3,
            "fast_days": 2,
            "workers": 5,
            "equipment_units": 1,
            "labor_rate_per_worker_day": 500,
            "equipment_rate_standard": 3000,
            "equipment_rate_fast": 4500,
            "material_cost": 50000,
        },
        {
            "task": "Column work",
            "predecessors": "Foundation",
            "standard_days": 4,
            "fast_days": 3,
            "workers": 6,
            "equipment_units": 1,
            "labor_rate_per_worker_day": 550,
            "equipment_rate_standard": 1500,
            "equipment_rate_fast": 2500,
            "material_cost": 80000,
        },
        {
            "task": "Brickwork",
            "predecessors": "Column work",
            "standard_days": 5,
            "fast_days": 4,
            "workers": 8,
            "equipment_units": 0,
            "labor_rate_per_worker_day": 500,
            "equipment_rate_standard": 0,
            "equipment_rate_fast": 0,
            "material_cost": 120000,
        },
        {
            "task": "Plastering",
            "predecessors": "Brickwork",
            "standard_days": 3,
            "fast_days": 2,
            "workers": 4,
            "equipment_units": 0,
            "labor_rate_per_worker_day": 500,
            "equipment_rate_standard": 0,
            "equipment_rate_fast": 0,
            "material_cost": 40000,
        },
        {
            "task": "Painting",
            "predecessors": "Plastering",
            "standard_days": 2,
            "fast_days": 1,
            "workers": 3,
            "equipment_units": 0,
            "labor_rate_per_worker_day": 450,
            "equipment_rate_standard": 0,
            "equipment_rate_fast": 0,
            "material_cost": 25000,
        },
    ]
)


# SIDEBAR: SAVED PROJECTS AND PROJECT CONSTRAINTS

with st.sidebar:

    st.header("Saved projects")

    saved_projects = [r["project_name"] for r in list_projects()]

    # Select an existing project from the database
    selected_saved_project = st.selectbox(
        "Load an existing project", [""] + saved_projects, key="load_project_choice"
    )

    # Load selected project and its saved optimization result
    if st.button(
        "Load selected project",
        use_container_width=True,
        disabled=not selected_saved_project,
    ):

        loaded = load_project(selected_saved_project)

        if loaded:

            project, task_rows, saved_result = loaded

            st.session_state["project_name_input"] = project["project_name"]
            st.session_state["budget_input"] = int(project["budget"])
            st.session_state["deadline_input"] = int(project["deadline"])
            st.session_state["workers_input"] = int(project["available_workers"])
            st.session_state["equipment_input"] = int(project["available_equipment"])

            st.session_state["task_editor_initial_data"] = (
                pd.DataFrame(task_rows) if task_rows else DEFAULT_TASKS.copy()
            )
            st.session_state["task_editor_version"] += 1

            if saved_result:

                st.session_state["schedule"] = pd.DataFrame(saved_result["schedule"])

                st.session_state["totals"] = saved_result["totals"]

                st.session_state["project_name"] = project["project_name"]

            else:

                st.session_state.pop("schedule", None)
                st.session_state.pop("totals", None)
                st.session_state.pop("project_name", None)

            st.success("Project loaded from database.")

            st.rerun()

    # Delete selected project from SQLite
    if st.button(
        "Delete selected project",
        use_container_width=True,
        disabled=not selected_saved_project,
    ):

        delete_project(selected_saved_project)

        st.session_state.pop("schedule", None)
        st.session_state.pop("totals", None)

        st.success("Project and its saved records deleted.")

        st.rerun()

    st.divider()

    # Project constraints
    st.header("Project constraints")

    project_name = st.text_input(
        "Project name", "Residential Building Demo", key="project_name_input"
    )

    budget = st.number_input(
        "Project budget (₹)", min_value=0, value=1000000, step=50000, key="budget_input"
    )

    deadline = st.number_input(
        "Deadline (days)", min_value=1, value=45, step=1, key="deadline_input"
    )

    available_workers = st.number_input(
        "Available workers", min_value=1, value=20, step=1, key="workers_input"
    )

    available_equipment = st.number_input(
        "Available equipment units", min_value=0, value=2, step=1, key="equipment_input"
    )


# CONSTRUCTION TASK EDITOR
if "task_editor_initial_data" not in st.session_state:
    st.session_state["task_editor_initial_data"] = DEFAULT_TASKS.copy()

st.subheader("1. Construction tasks and costs")

st.write(
    "Each task has a standard and a faster execution option. "
    "The optimizer chooses one option, subject to worker, equipment, "
    "dependency, deadline and budget constraints."
)

tasks = st.data_editor(
    st.session_state["task_editor_initial_data"],
    key=f"task_editor_{st.session_state['task_editor_version']}",
    num_rows="dynamic",
    use_container_width=True,
    hide_index=True,
    column_config={
        "task": st.column_config.TextColumn("Task name", required=True),
        "predecessors": st.column_config.TextColumn("Predecessors"),
        "standard_days": st.column_config.NumberColumn(
            "Standard days", min_value=1, step=1
        ),
        "fast_days": st.column_config.NumberColumn("Fast days", min_value=1, step=1),
        "workers": st.column_config.NumberColumn("Workers needed", min_value=1, step=1),
        "equipment_units": st.column_config.NumberColumn(
            "Equipment units", min_value=0, step=1
        ),
        "labor_rate_per_worker_day": st.column_config.NumberColumn(
            "Labor ₹ / worker / day", min_value=0, step=50
        ),
        "equipment_rate_standard": st.column_config.NumberColumn(
            "Standard equipment ₹ / day", min_value=0, step=100
        ),
        "equipment_rate_fast": st.column_config.NumberColumn(
            "Fast equipment ₹ / day", min_value=0, step=100
        ),
        "material_cost": st.column_config.NumberColumn(
            "Material cost ₹ (fixed)", min_value=0, step=1000
        ),
    },
)


# SAVE PROJECT INPUTS TO SQLITE DATABASE

db_col1, db_col2 = st.columns([1, 2])

with db_col1:

    if st.button("Save project inputs to database", use_container_width=True):

        try:

            if not project_name.strip():

                st.error("Enter a project name before saving.")

            else:

                save_project(
                    project_name.strip(),
                    budget,
                    deadline,
                    available_workers,
                    available_equipment,
                    tasks,
                )

                st.success("Project inputs saved in construction.db.")

        except Exception as e:

            st.error(f"Database save failed: {e}")


with db_col2:

    st.caption(".")


# GOOGLE OR-TOOLS OPTIMIZATION FUNCTION

# This function creates a CP-SAT optimization model.
# It considers:
# 1. Construction task durations.
# 2. Standard and fast execution choices.
# 3. Worker availability.
# 4. Equipment availability.
# 5. Task dependencies.
# 6. Project deadline.
# 7. Project budget.
# 8. Total construction cost.


def solve(data, workers_cap, equipment_cap, budget_cap, deadline_cap):

    # Check whether construction tasks exist
    if data.empty:

        raise ValueError("Add at least one construction task.")

    # Reset index so solver task indices remain consistent
    data = data.reset_index(drop=True)

    required = [
        "task",
        "predecessors",
        "standard_days",
        "fast_days",
        "workers",
        "equipment_units",
        "labor_rate_per_worker_day",
        "equipment_rate_standard",
        "equipment_rate_fast",
        "material_cost",
    ]

    for c in required:

        if c not in data.columns:

            raise ValueError(f"Missing column: {c}")

    data = data.copy().fillna("")

    names = [str(x).strip() for x in data["task"]]

    # Validate task names
    if any(not n for n in names) or len(set(names)) != len(names):

        raise ValueError("Task names must be non-empty and unique.")

    name_to_i = {n: i for i, n in enumerate(names)}

    n = len(data)

    # Create Google OR-Tools CP-SAT model
    model = cp_model.CpModel()

    horizon = max(1, int(deadline_cap))

    starts = []
    ends = []
    durations = []
    choices = []

    intervals_workers = []
    demands_workers = []

    intervals_equipment = []
    demands_equipment = []

    task_costs = []

    # CREATE VARIABLES FOR EACH CONSTRUCTION TASK
    for i, row in data.iterrows():

        idx = len(starts)

        sd = int(row["standard_days"])
        fd = int(row["fast_days"])

        w = int(row["workers"])
        eq = int(row["equipment_units"])

        if min(sd, fd, w) < 1 or eq < 0:

            raise ValueError(f"Invalid duration/resource requirement for {names[idx]}.")

        if w > workers_cap or eq > equipment_cap:

            raise ValueError(
                f"{names[idx]} needs more workers/equipment "
                "than the total available capacity."
            )

        # Start and finish day variables
        start = model.NewIntVar(0, horizon, f"start_{idx}")

        end = model.NewIntVar(0, horizon, f"end_{idx}")

        # Binary variables for execution options
        use_standard = model.NewBoolVar(f"standard_{idx}")

        use_fast = model.NewBoolVar(f"fast_{idx}")

        # Exactly one execution option must be selected
        model.Add(use_standard + use_fast == 1)

        # Calculate selected task duration
        duration = model.NewIntVar(min(sd, fd), max(sd, fd), f"duration_{idx}")

        model.Add(duration == sd * use_standard + fd * use_fast)

        # End day = Start day + Duration
        model.Add(end == start + duration)

        starts.append(start)
        ends.append(end)
        durations.append(duration)

        choices.append((use_standard, use_fast))

        # WORKER AND EQUIPMENT RESOURCE INTERVALS

        # Optional intervals activate only the selected option.
        # They allow OR-Tools to check resource availability.

        for option, present, days in [
            ("std", use_standard, sd),
            ("fast", use_fast, fd),
        ]:

            interval = model.NewOptionalIntervalVar(
                start, days, end, present, f"int_{option}_{idx}"
            )

            intervals_workers.append(interval)
            demands_workers.append(w)

            if eq:

                intervals_equipment.append(interval)
                demands_equipment.append(eq)

        # CALCULATE STANDARD AND FAST EXECUTION COSTS

        labor = int(row["labor_rate_per_worker_day"]) * w

        std_cost = (
            labor * sd
            + int(row["equipment_rate_standard"]) * sd
            + int(row["material_cost"])
        )

        fast_cost = (
            labor * fd
            + int(row["equipment_rate_fast"]) * fd
            + int(row["material_cost"])
        )

        # Cost depends on selected execution option
        task_costs.append(std_cost * use_standard + fast_cost * use_fast)

    # APPLY RESOURCE CAPACITY CONSTRAINTS

    # Total simultaneous worker demand cannot exceed availability.
    model.AddCumulative(intervals_workers, demands_workers, int(workers_cap))

    # Total simultaneous equipment demand cannot exceed availability.
    if intervals_equipment:

        model.AddCumulative(intervals_equipment, demands_equipment, int(equipment_cap))

    # APPLY CONSTRUCTION TASK DEPENDENCIES
    # A task cannot start until its predecessor tasks are completed.

    for i, row in data.iterrows():

        pred_text = str(row["predecessors"]).strip()

        if pred_text:

            for pred in [p.strip() for p in pred_text.split(",") if p.strip()]:

                if pred not in name_to_i:

                    raise ValueError(
                        f"Unknown predecessor '{pred}' " f"for task '{names[i]}'."
                    )

                p = name_to_i[pred]

                if p == i:

                    raise ValueError(f"Task '{names[i]}' cannot depend on itself.")

                model.Add(starts[i] >= ends[p])

    # PROJECT COMPLETION TIME
    # Makespan represents the completion day of the entire project.

    makespan = model.NewIntVar(0, horizon, "project_completion_day")

    model.AddMaxEquality(makespan, ends)

    # Calculate total project cost
    total_cost = sum(task_costs)

    # Minimize total project cost
    model.Minimize(total_cost * 100 + makespan)

    # Project must finish within deadline
    model.Add(makespan <= int(deadline_cap))

    # Project cost must remain within budget
    model.Add(total_cost <= int(budget_cap))

    # RUN GOOGLE OR-TOOLS SOLVER
    solver = cp_model.CpSolver()

    # Maximum solver execution time
    solver.parameters.max_time_in_seconds = 10.0

    # Use multiple search workers
    solver.parameters.num_search_workers = 8

    status = solver.Solve(model)

    # Check whether a feasible solution exists
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):

        return None, solver.StatusName(status)

    # GENERATE OPTIMIZED CONSTRUCTION SCHEDULE
    rows = []

    total_labor = 0
    total_equipment = 0
    total_material = 0

    for i, row in data.iterrows():

        use_std, use_fast = choices[i]

        fast = solver.Value(use_fast) == 1

        days = int(row["fast_days"] if fast else row["standard_days"])

        eq_rate = int(
            row["equipment_rate_fast"] if fast else row["equipment_rate_standard"]
        )

        labor_cost = int(row["workers"]) * int(row["labor_rate_per_worker_day"]) * days

        equipment_cost = eq_rate * days

        material_cost = int(row["material_cost"])

        total_labor += labor_cost
        total_equipment += equipment_cost
        total_material += material_cost

        rows.append(
            {
                "Task": names[i],
                "Selected option": ("Fast" if fast else "Standard"),
                "Start day": (solver.Value(starts[i]) + 1),
                "Finish day": solver.Value(ends[i]),
                "Duration (days)": days,
                "Workers": int(row["workers"]),
                "Equipment units": int(row["equipment_units"]),
                "Labor cost (₹)": labor_cost,
                "Equipment cost (₹)": equipment_cost,
                "Material cost (₹)": material_cost,
                "Total task cost (₹)": (labor_cost + equipment_cost + material_cost),
            }
        )

    # Convert schedule rows into Pandas DataFrame
    result = pd.DataFrame(rows)

    # Store project totals
    totals = {
        "completion": solver.Value(makespan),
        "labor": total_labor,
        "equipment": total_equipment,
        "materials": total_material,
        "cost": (total_labor + total_equipment + total_material),
        "status": solver.StatusName(status),
    }

    return (result, totals), solver.StatusName(status)


# 10. OPTIMIZE PROJECT BUTTON
# When the user clicks Optimize Project:
# 1. Send task data and constraints to the solver.
# 2. Find the optimized construction plan.
# 3. Store the results in Streamlit session state.

if st.button("Optimize Project", type="primary", use_container_width=True):

    try:

        result, status = solve(
            tasks, available_workers, available_equipment, budget, deadline
        )

        if result is None:

            st.error(
                f"No feasible solution found "
                f"(solver status: {status}). "
                "Increase resources, budget or deadline, "
                "or review task dependencies."
            )

        else:

            schedule, totals = result

            st.session_state["schedule"] = schedule

            st.session_state["totals"] = totals

            st.session_state["project_name"] = project_name

    except Exception as e:

        st.error(str(e))


# DISPLAY OPTIMIZATION RESULTS
if "schedule" in st.session_state:

    schedule = st.session_state["schedule"]

    totals = st.session_state["totals"]

    st.divider()

    st.subheader("2. Optimized results")

    # Display solver status
    st.success("A feasible plan was found.")

    # PROJECT SUMMARY METRICS
    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Completion time", f"{totals['completion']} days")

    c2.metric("Estimated total cost", f"₹{totals['cost']:,.0f}")

    c3.metric("Budget remaining", f"₹{budget - totals['cost']:,.0f}")

    c4.metric("Deadline remaining", f"{deadline - totals['completion']} days")

    # OPTIMIZED TASK SCHEDULE TABLE
    st.subheader("Optimized task schedule")

    st.dataframe(schedule, use_container_width=True, hide_index=True)

    # CONSTRUCTION GANTT CHART
    st.subheader("Construction Gantt Chart")

    chart_df = schedule.copy()

    # Convert start day into zero-based bar position
    chart_df["Start offset"] = chart_df["Start day"] - 1

    # Create Plotly figure
    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=chart_df["Duration (days)"],
            y=chart_df["Task"],
            base=chart_df["Start offset"],
            orientation="h",
            # Blue for Fast and green for Standard
            marker_color=[
                "#4DA6FF" if option == "Fast" else "#2ECC71"
                for option in chart_df["Selected option"]
            ],
            # Additional information displayed on hover
            customdata=chart_df[["Start day", "Finish day", "Workers"]],
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Duration: %{x} days<br>"
                "Start day: %{customdata[0]}<br>"
                "Finish day: %{customdata[1]}<br>"
                "Workers: %{customdata[2]}"
                "<extra></extra>"
            ),
        )
    )

    # Configure Gantt chart layout
    fig.update_layout(
        title="Construction Gantt Chart (Days)",
        xaxis_title="Project Day",
        yaxis_title="Construction Tasks",
        height=420,
        template="plotly_dark",
        showlegend=False,
        margin=dict(l=30, r=30, t=65, b=50),
    )

    # Display first task at the top
    fig.update_yaxes(autorange="reversed")

    # Configure numeric project-day axis
    fig.update_xaxes(
        title="Project Day",
        range=[0, totals["completion"] + 1],
        dtick=1,
        tickformat="d",
        showgrid=True,
    )

    # Display Gantt chart
    st.plotly_chart(fig, use_container_width=True)

    # COST BREAKDOWN AND COST DISTRIBUTION
    st.divider()

    st.subheader("Cost Breakdown")

    cost_df = pd.DataFrame(
        [
            {"Category": "Labor", "Cost (₹)": totals["labor"]},
            {"Category": "Equipment", "Cost (₹)": totals["equipment"]},
            {"Category": "Materials", "Cost (₹)": totals["materials"]},
        ]
    )

    # Two columns keep the cost table and pie chart
    a, b = st.columns(2, gap="large")

    # Left column: Cost table
    with a:

        st.subheader("Cost by Category")

        st.dataframe(cost_df, use_container_width=True, hide_index=True, height=320)

    # Right column: Cost distribution pie chart
    with b:

        st.subheader("Estimated Cost Distribution")

        pie_fig = px.pie(
            cost_df,
            names="Category",
            values="Cost (₹)",
            hole=0.35,
            color_discrete_sequence=["#3984CF", "#1A8D4A", "#DD5353"],
        )

        # Configure pie chart size and appearance
        pie_fig.update_layout(
            height=320,
            template="plotly_dark",
            margin=dict(l=10, r=10, t=20, b=20),
            legend=dict(
                orientation="h", yanchor="bottom", y=-0.1, xanchor="center", x=0.5
            ),
        )

        st.plotly_chart(pie_fig, use_container_width=True)

    # SAVE OPTIMIZATION RESULTS TO SQLITE
    # Save both project inputs and optimized results.
    # This allows users to load the project later.

    if st.button("Save optimization result to database", use_container_width=True):

        try:

            # Save current project inputs
            save_project(
                project_name.strip(),
                budget,
                deadline,
                available_workers,
                available_equipment,
                tasks,
            )

            # Save optimization summary and task schedule
            save_optimization(
                project_name.strip(), totals, schedule.to_dict(orient="records")
            )

            st.success("Optimization result saved in SQLite.")

        except Exception as e:

            st.error(f"Could not save optimization result: {e}")

    # DOWNLOAD OPTIMIZED CONSTRUCTION SCHEDULE
    # Export optimized task schedule as CSV

    csv = schedule.to_csv(index=False).encode("utf-8")

    st.download_button(
        "Download optimized schedule (CSV)",
        csv,
        "optimized_construction_schedule.csv",
        "text/csv",
    )


# MESSAGE WHEN OPTIMIZATION HAS NOT BEEN RUN
else:

    st.subheader("2. Optimization output")

    st.write(
        "Click Optimize Project to generate a schedule, "
        "resource-feasible plan, cost estimate and Gantt chart."
    )

    st.caption(
        "Try changing worker availability, equipment availability, "
        "budget, deadline or task costs to see how the "
        "optimized result changes."
    )
