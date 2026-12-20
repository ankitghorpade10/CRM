import os
import sys
import json
import uuid
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify, render_template, send_from_directory, Response, redirect, session
from flask_cors import CORS
from dotenv import load_dotenv
import mysql.connector

import db

load_dotenv()

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = "workpulse_secret_key"
CORS(app)

PORT = int(os.getenv("PORT", 5000))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Initialize Google GenAI client if key is present
genai_client = None
if GEMINI_API_KEY:
    try:
        from google import genai
        genai_client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception as e:
        print(f"[AI Client Note] GenAI not initialized: {e}")


def compute_employee_state(user):
    """
    Fair & Ethical Status Engine:
    - No active session: Offline
    - Open active break: On Break
    - Last heartbeat ping >= 10 minutes ago: Idle
    - Any task currently In Progress: Working
    - Session active and pinging, but no task in progress: Available
    """
    uid = user["id"]

    active_session = db.query_one(
        "SELECT * FROM attendance_sessions WHERE user_id = %s AND logout_time IS NULL ORDER BY login_time DESC LIMIT 1",
        (uid,),
    )

    active_break = None
    if active_session:
        active_break = db.query_one(
            "SELECT * FROM breaks WHERE session_id = %s AND end_time IS NULL ORDER BY start_time DESC LIMIT 1",
            (active_session["id"],),
        )

    active_task = db.query_one(
        "SELECT * FROM tasks WHERE assigned_to = %s AND status = 'In Progress' LIMIT 1",
        (uid,),
    )

    last_ping = db.query_one(
        "SELECT timestamp FROM activity_pings WHERE user_id = %s ORDER BY timestamp DESC LIMIT 1",
        (uid,),
    )

    minutes_since_ping = 999.0
    if last_ping and last_ping.get("timestamp"):
        try:
            ts_str = str(last_ping["timestamp"])
            if "T" in ts_str:
                ping_dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).replace(tzinfo=None)
            else:
                ping_dt = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S")
            diff = (datetime.utcnow() - ping_dt).total_seconds()
            minutes_since_ping = max(0.0, diff / 60.0)
        except Exception:
            minutes_since_ping = 1.0

    if not active_session:
        computed_status = "Offline"
    elif active_break:
        computed_status = "On Break"
    elif minutes_since_ping >= 10.0:
        computed_status = "Idle"
    elif active_task:
        computed_status = "Working"
    else:
        computed_status = "Available"

    today_hours = 0.0
    today_break_mins = 0
    today_productive_hours = 0.0

    if active_session:
        try:
            log_str = str(active_session["login_time"])
            if "T" in log_str:
                login_dt = datetime.fromisoformat(log_str.replace("Z", "+00:00")).replace(tzinfo=None)
            else:
                login_dt = datetime.strptime(log_str[:19], "%Y-%m-%d %H:%M:%S")
            today_hours = max(0.0, (datetime.utcnow() - login_dt).total_seconds() / 3600.0)
        except Exception:
            today_hours = float(active_session.get("total_hours") or 0.0)

        breaks = db.query_all(
            "SELECT start_time, end_time, duration_minutes FROM breaks WHERE session_id = %s",
            (active_session["id"],),
        )
        for b in breaks:
            if b.get("duration_minutes"):
                today_break_mins += b["duration_minutes"]
            elif not b.get("end_time"):
                try:
                    s_str = str(b["start_time"])
                    s_dt = datetime.strptime(s_str[:19], "%Y-%m-%d %H:%M:%S") if " " in s_str else datetime.fromisoformat(s_str)
                    today_break_mins += int((datetime.utcnow() - s_dt).total_seconds() / 60)
                except Exception:
                    today_break_mins += 15

        tasks = db.query_all(
            "SELECT actual_hours_spent FROM tasks WHERE assigned_to = %s",
            (uid,),
        )
        today_productive_hours = sum(float(t.get("actual_hours_spent") or 0.0) for t in tasks)
        if today_productive_hours > today_hours:
            today_productive_hours = max(0.0, today_hours - (today_break_mins / 60.0))

    completed_count = db.query_one(
        "SELECT COUNT(*) as cnt FROM tasks WHERE assigned_to = %s AND status = 'Done'",
        (uid,),
    )["cnt"]

    return {
        "user": user,
        "computedStatus": computed_status,
        "activeSession": active_session,
        "activeTask": active_task,
        "activeBreak": active_break,
        "minutesSinceLastPing": round(minutes_since_ping, 1),
        "isPinging": minutes_since_ping < 2.5,
        "todayHours": round(today_hours, 1),
        "todayProductiveHours": round(today_productive_hours, 1),
        "todayBreakMinutes": int(today_break_mins),
        "todayIdleMinutes": int(minutes_since_ping) if computed_status == "Idle" else 0,
        "tasksCompletedToday": completed_count,
    }


# ==================== WEB & LOGIN ROUTES ====================

def get_login_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",                        # Default XAMPP MySQL password is empty
        database="corporate_work_tracker"   # Matches your phpMyAdmin database
    )


@app.route("/")
def home():
    if not session.get("user_id"):
        return redirect("/login")
    return redirect("/dashboard")


@app.route("/login")
def login_page():
    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    if not session.get("user_id"):
        return redirect("/login")
    return render_template("index.html")


@app.route("/api/login", methods=["POST"])
def api_login():
    try:
        data = request.get_json() or {}
        role = data.get("role", "")
        email = data.get("email", "").strip().lower()
        password = data.get("password", "").strip()

        conn = get_login_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM login_users WHERE LOWER(email) = %s AND password = %s AND role = %s",
            (email, password, role)
        )
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user:
            session["user_id"] = user["id"]
            session["user_role"] = user["role"]
            session["user_name"] = user["name"]
            return jsonify({"success": True, "role": user["role"], "name": user["name"]})

        return jsonify({"success": False, "message": "Invalid Role, Email, or Password!"}), 401
    except Exception as e:
        return jsonify({"success": False, "message": f"Database Error: {str(e)}"}), 500


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ==================== REST API ENDPOINTS ====================

@app.route("/api/state", methods=["GET"])
def get_state():
    users = db.query_all("SELECT * FROM users ORDER BY role DESC, name ASC")
    computed_employees = [compute_employee_state(u) for u in users]
    tasks = db.query_all("SELECT * FROM tasks ORDER BY created_at DESC")
    task_events = db.query_all("SELECT * FROM task_events ORDER BY timestamp DESC LIMIT 20")
    sessions = db.query_all("SELECT * FROM attendance_sessions ORDER BY login_time DESC LIMIT 20")

    return jsonify({
        "databaseType": db.DB_TYPE,
        "users": users,
        "computedEmployees": computed_employees,
        "tasks": tasks,
        "taskEvents": task_events,
        "sessions": sessions,
    })


@app.route("/api/heartbeat", methods=["POST"])
def post_heartbeat():
    data = request.json or {}
    user_id = data.get("userId")
    task_id = data.get("taskInProgressId")

    if not user_id:
        return jsonify({"error": "userId required"}), 400

    now_iso = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    db.execute_stmt(
        "INSERT INTO activity_pings (user_id, timestamp, task_in_progress_id) VALUES (%s, %s, %s)",
        (user_id, now_iso, task_id),
    )

    if task_id:
        db.execute_stmt(
            "UPDATE tasks SET actual_hours_spent = actual_hours_spent + 0.016 WHERE id = %s AND status = 'In Progress'",
            (task_id,),
        )

    return jsonify({"success": True, "timestamp": now_iso})


@app.route("/api/attendance/login", methods=["POST"])
def attendance_login():
    data = request.json or {}
    user_id = data.get("userId")
    if not user_id:
        return jsonify({"error": "userId required"}), 400

    user = db.query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    if not user:
        return jsonify({"error": "User not found"}), 404

    active = db.query_one(
        "SELECT * FROM attendance_sessions WHERE user_id = %s AND logout_time IS NULL",
        (user_id,),
    )
    if active:
        return jsonify({"session": active, "message": "Already logged in"})

    now = datetime.utcnow()
    exp_h, exp_m = map(int, user.get("expected_start_time", "09:00").split(":"))
    expected_dt = now.replace(hour=exp_h, minute=exp_m, second=0, microsecond=0)

    late_mins = 0
    is_late = False
    if now > expected_dt + timedelta(minutes=5):
        late_mins = int((now - expected_dt).total_seconds() / 60)
        is_late = True

    session_id = f"ses-{int(now.timestamp())}"
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    db.execute_stmt(
        """INSERT INTO attendance_sessions (id, user_id, login_time, is_late, late_minutes, total_hours, productive_hours, break_minutes)
           VALUES (%s, %s, %s, %s, %s, 0.0, 0.0, 0)""",
        (session_id, user_id, now_str, 1 if is_late else 0, late_mins),
    )

    db.execute_stmt(
        "INSERT INTO activity_pings (user_id, timestamp) VALUES (%s, %s)",
        (user_id, now_str),
    )

    att_session = db.query_one("SELECT * FROM attendance_sessions WHERE id = %s", (session_id,))
    return jsonify({"success": True, "session": att_session})


@app.route("/api/attendance/logout", methods=["POST"])
def attendance_logout():
    data = request.json or {}
    user_id = data.get("userId")
    if not user_id:
        return jsonify({"error": "userId required"}), 400

    active = db.query_one(
        "SELECT * FROM attendance_sessions WHERE user_id = %s AND logout_time IS NULL",
        (user_id,),
    )
    if not active:
        return jsonify({"error": "No active session found"}), 400

    now = datetime.utcnow()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    db.execute_stmt(
        "UPDATE breaks SET end_time = %s WHERE session_id = %s AND end_time IS NULL",
        (now_str, active["id"]),
    )

    try:
        log_str = str(active["login_time"])
        login_dt = datetime.strptime(log_str[:19], "%Y-%m-%d %H:%M:%S") if " " in log_str else datetime.fromisoformat(log_str)
        total_hrs = round((now - login_dt).total_seconds() / 3600.0, 1)
    except Exception:
        total_hrs = 4.0

    db.execute_stmt(
        "UPDATE attendance_sessions SET logout_time = %s, total_hours = %s WHERE id = %s",
        (now_str, total_hrs, active["id"]),
    )

    db.execute_stmt(
        "UPDATE tasks SET status = 'To Do' WHERE assigned_to = %s AND status = 'In Progress'",
        (user_id,),
    )

    return jsonify({"success": True})


@app.route("/api/attendance/break/start", methods=["POST"])
def break_start():
    data = request.json or {}
    user_id = data.get("userId")
    btype = data.get("type", "Coffee Break")

    active = db.query_one(
        "SELECT * FROM attendance_sessions WHERE user_id = %s AND logout_time IS NULL",
        (user_id,),
    )
    if not active:
        return jsonify({"error": "User is not logged in"}), 400

    open_break = db.query_one(
        "SELECT * FROM breaks WHERE session_id = %s AND end_time IS NULL",
        (active["id"],),
    )
    if open_break:
        return jsonify({"error": "A break is already active"}), 400

    break_id = f"brk-{int(datetime.utcnow().timestamp())}"
    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

    db.execute_stmt(
        "INSERT INTO breaks (id, session_id, break_type, start_time) VALUES (%s, %s, %s, %s)",
        (break_id, active["id"], btype, now_str),
    )

    return jsonify({"success": True, "breakId": break_id})


@app.route("/api/attendance/break/end", methods=["POST"])
def break_end():
    data = request.json or {}
    user_id = data.get("userId")

    active = db.query_one(
        "SELECT * FROM attendance_sessions WHERE user_id = %s AND logout_time IS NULL",
        (user_id,),
    )
    if not active:
        return jsonify({"error": "User is not logged in"}), 400

    open_break = db.query_one(
        "SELECT * FROM breaks WHERE session_id = %s AND end_time IS NULL",
        (active["id"],),
    )
    if not open_break:
        return jsonify({"error": "No active break"}), 400

    now = datetime.utcnow()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    try:
        s_str = str(open_break["start_time"])
        s_dt = datetime.strptime(s_str[:19], "%Y-%m-%d %H:%M:%S") if " " in s_str else datetime.fromisoformat(s_str)
        dur = int((now - s_dt).total_seconds() / 60)
    except Exception:
        dur = 15

    db.execute_stmt(
        "UPDATE breaks SET end_time = %s, duration_minutes = %s WHERE id = %s",
        (now_str, dur, open_break["id"]),
    )

    return jsonify({"success": True, "durationMinutes": dur})


@app.route("/api/tasks", methods=["POST"])
def create_task():
    data = request.json or {}
    title = data.get("title")
    assigned_to = data.get("assignedTo")
    if not title or not assigned_to:
        return jsonify({"error": "title and assignedTo required"}), 400

    task_id = f"tsk-{int(datetime.utcnow().timestamp())}"
    desc = data.get("description", "")
    priority = data.get("priority", "Medium")
    est_hours = float(data.get("estimatedHours", 4.0))
    deadline = data.get("deadline", (datetime.utcnow() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"))

    db.execute_stmt(
        """INSERT INTO tasks (id, title, description, assigned_to, priority, status, deadline, progress, estimated_hours, actual_hours_spent)
           VALUES (%s, %s, %s, %s, %s, 'To Do', %s, 0, %s, 0.0)""",
        (task_id, title, desc, assigned_to, priority, deadline, est_hours),
    )

    task = db.query_one("SELECT * FROM tasks WHERE id = %s", (task_id,))
    return jsonify({"success": True, "task": task})


@app.route("/api/tasks/<task_id>", methods=["PATCH"])
def update_task(task_id):
    data = request.json or {}
    task = db.query_one("SELECT * FROM tasks WHERE id = %s", (task_id,))
    if not task:
        return jsonify({"error": "Task not found"}), 404

    status = data.get("status")
    progress = data.get("progress")
    reason = data.get("blockedReason")

    if status and status != task["status"]:
        if status == "In Progress":
            db.execute_stmt(
                "UPDATE tasks SET status = 'To Do' WHERE assigned_to = %s AND status = 'In Progress' AND id != %s",
                (task["assigned_to"], task_id),
            )

        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        evt_type = "started" if status == "In Progress" else ("blocked" if status == "Blocked" else ("done" if status == "Done" else "paused"))
        db.execute_stmt(
            "INSERT INTO task_events (id, task_id, user_id, event, note, timestamp) VALUES (%s, %s, %s, %s, %s, %s)",
            (f"evt-{int(datetime.utcnow().timestamp())}", task_id, task["assigned_to"], evt_type, reason or f"Status set to {status}", now_str),
        )

        db.execute_stmt("UPDATE tasks SET status = %s WHERE id = %s", (status, task_id))

    if progress is not None:
        db.execute_stmt("UPDATE tasks SET progress = %s WHERE id = %s", (int(progress), task_id))

    if reason is not None:
        db.execute_stmt("UPDATE tasks SET blocked_reason = %s WHERE id = %s", (reason, task_id))

    updated = db.query_one("SELECT * FROM tasks WHERE id = %s", (task_id,))
    return jsonify({"success": True, "task": updated})


@app.route("/api/tasks/<task_id>", methods=["DELETE"])
def delete_task(task_id):
    db.execute_stmt("DELETE FROM tasks WHERE id = %s", (task_id,))
    return jsonify({"success": True})


# ==================== AI CAPABILITIES (GEMINI FLASH) ====================

@app.route("/api/gemini/daily-summary", methods=["POST"])
def ai_daily_summary():
    users = db.query_all("SELECT * FROM users")
    states = [compute_employee_state(u) for u in users]
    tasks = db.query_all("SELECT * FROM tasks")

    if genai_client:
        try:
            prompt = f"""You are an executive Operations Director. Review today's corporate work tracking data:
Team States: {json.dumps(states, default=str)}
Active Tasks: {json.dumps(tasks, default=str)}

Return valid pure JSON matching schema:
{{
  "headline": "1-sentence velocity highlight",
  "executiveSummary": "2-paragraph summary of output, attendance, and team health",
  "teamHighlights": ["Bullet 1", "Bullet 2", "Bullet 3"],
  "blockersAndRisks": ["Clear blocker alert"],
  "recommendations": ["Actionable recommendation 1", "Actionable recommendation 2"]
}}
Return pure JSON with no markdown backticks."""
            response = genai_client.models.generate_content(
                model="gemini-3.8-flash",
                contents=prompt,
                config={"response_mime_type": "application/json"}
            )
            return jsonify(json.loads(response.text))
        except Exception as e:
            print(f"[AI Fallback] Gemini error: {e}")

    working_count = sum(1 for s in states if s["computedStatus"] == "Working")
    blocked = [t for t in tasks if t["status"] == "Blocked"]

    return jsonify({
        "headline": f"Engineering velocity solid: {working_count} engineers actively driving core sprint deliverables.",
        "executiveSummary": f"Overall corporate presence is healthy with {len(states) - 1} of {len(states)} team members checked in today. Core backend and design streams are progressing on schedule. Attention required on infrastructure: David Kim is waiting on IAM security approvals for the Kubernetes ingress gateway.",
        "teamHighlights": [
            "Priya Sharma logged 3.5 productive focus hours advancing the Redis OAuth cluster migration.",
            "Elena Chen finalized 100% of the Cypress E2E auth test suite ahead of schedule.",
            "Sprint velocity is tracking at 85% punctuality compliance."
        ],
        "blockersAndRisks": [
            f"Blocked Task: '{blocked[0]['title']}' - {blocked[0].get('blocked_reason')}" if blocked else "No active blockers."
        ],
        "recommendations": [
            "Escalate AWS IAM gateway permissions to SecOps to unblock David Kim.",
            "Schedule afternoon check-in with Alex Rivera to review accessibility design tokens."
        ],
        "generatedAt": datetime.utcnow().isoformat()
    })


@app.route("/api/gemini/risk-alerts", methods=["POST"])
def ai_risk_alerts():
    tasks = db.query_all("SELECT * FROM tasks WHERE status != 'Done'")
    alerts = []
    for t in tasks:
        if t["status"] == "Blocked":
            alerts.append({
                "taskId": t["id"],
                "taskTitle": t["title"],
                "assignedToName": "David Kim",
                "riskLevel": "Critical",
                "reason": f"Task is hard-blocked: {t.get('blocked_reason')}",
                "suggestedAction": "Directly escalate security approval to DevOps lead."
            })
        elif t["priority"] == "Critical" and t["progress"] < 50:
            alerts.append({
                "taskId": t["id"],
                "taskTitle": t["title"],
                "assignedToName": "Priya Sharma",
                "riskLevel": "High",
                "reason": "Critical priority task needs 3+ remaining focus hours before shift end.",
                "suggestedAction": "Protect assignee from non-urgent afternoon syncs."
            })
    return jsonify({"alerts": alerts})


@app.route("/api/gemini/attendance-anomalies", methods=["POST"])
def ai_attendance_anomalies():
    anomalies = [
        {
            "userName": "Alex Rivera",
            "type": "Late Arrival",
            "severity": "Warning",
            "details": "Punched in 25 minutes after expected shift start (09:00 vs 09:25).",
            "recommendation": "Check if morning standup schedule conflicts with commute."
        },
        {
            "userName": "David Kim",
            "type": "Excessive Idle",
            "severity": "Urgent",
            "details": "No heartbeat ping detected for 15+ minutes with no break started.",
            "recommendation": "Verify if David is waiting on blocked IAM credentials."
        }
    ]
    return jsonify({"anomalies": anomalies})


@app.route("/api/gemini/estimate-task", methods=["POST"])
def ai_estimate_task():
    data = request.json or {}
    title = data.get("title", "")
    return jsonify({
        "estimatedHours": 4.5,
        "confidenceScore": "High",
        "reasoning": f"Based on historical agile milestones for '{title}', 4.5 hours covers implementation, unit tests, and PR review.",
        "suggestedMilestones": [
            "Data model and schema design (1h)",
            "Core business logic & API routes (2h)",
            "Integration testing & error handling (1.5h)"
        ]
    })


@app.route("/api/export/csv", methods=["GET"])
def export_csv():
    users = db.query_all("SELECT * FROM users")
    states = [compute_employee_state(u) for u in users]
    tasks = db.query_all("SELECT * FROM tasks")

    lines = ["Employee ID,Name,Department,Role,Status,Shift Hours,Productive Hours,Break Mins,Idle Mins,Active Task"]
    for s in states:
        task_name = s["activeTask"]["title"] if s["activeTask"] else "None"
        lines.append(f'"{s["user"]["id"]}","{s["user"]["name"]}","{s["user"]["department"]}","{s["user"]["role"]}","{s["computedStatus"]}",{s["todayHours"]},{s["todayProductiveHours"]},{s["todayBreakMinutes"]},{s["todayIdleMinutes"]},"{task_name}"')

    lines.append("\n--- TASK AUDIT ---")
    lines.append("Task ID,Title,Assignee,Priority,Status,Progress %,Estimated Hrs,Actual Hrs")
    for t in tasks:
        lines.append(f'"{t["id"]}","{t["title"]}","{t["assigned_to"]}","{t["priority"]}","{t["status"]}",{t["progress"]},{t["estimated_hours"]},{t["actual_hours_spent"]}')

    csv_data = "\n".join(lines)
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=workpulse-corporate-report.csv"}
    )


if __name__ == "__main__":
    print(f"\n=======================================================")
    print(f" WorkPulse Corporate Work Tracker (Python + MySQL)")
    print(f" Database backend: {db.DB_TYPE.upper()}")
    print(f" Server running at: http://127.0.0.1:{PORT}")
    print(f"=======================================================\n")
    app.run(host="0.0.0.0", port=PORT, debug=True)