# 🏢 Employee Record Management System

A full-featured Human Resource Management System built with **Python Flask**, **Bootstrap 5**, **Chart.js**, and **SQLite**.

---

## 🚀 Features

### Core Modules
- **Dashboard** — Stats, charts (growth trend, dept distribution, salary), recent activity
- **Employee Management** — Full CRUD, photo upload, search, filter, sort, pagination
- **Attendance** — Mark daily attendance, check-in/out times, view by date
- **Leave Management** — Apply, approve/reject leave requests with type categories
- **Payroll Overview** — Salary breakdown, department payroll distribution

### Advanced Features
- 🔐 Secure Login with password hashing (Werkzeug)
- 🌓 Dark / Light Mode toggle (persisted in localStorage)
- 📤 Export employees to CSV
- 📥 Import employees from CSV
- 🖼️ Profile photo upload
- 💾 Database backup & restore
- 📊 Chart.js charts (line, doughnut, bar)
- 🔔 Toast notifications
- ✅ Duplicate Employee ID validation
- 🗑️ Confirm-before-delete modal
- 📱 Fully responsive (mobile-friendly)
- ⭐ Performance ratings
- 📜 Activity log

---

## 🛠️ Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the app
python app.py
```

Then open: **http://localhost:5000**

**Default credentials:** `admin` / `admin123`

---

## 📁 Folder Structure

```
HR-Management-System/
├── app.py                  # Main Flask application
├── database.db             # SQLite database (auto-created)
├── requirements.txt
├── static/
│   ├── css/main.css        # Premium stylesheet
│   ├── js/main.js          # Sidebar, dark mode, counters
│   └── uploads/            # Employee photos
└── templates/
    ├── base.html           # Sidebar + navbar layout
    ├── login.html
    ├── dashboard.html
    ├── view_employee.html
    ├── add_employee.html
    ├── edit_employee.html
    ├── employee_profile.html
    ├── attendance.html
    ├── leaves.html
    ├── payroll.html
    ├── settings.html
    └── 404.html
```

---

## 🗄️ Database Schema

| Table | Description |
|-------|-------------|
| `employees` | Core employee records (extended) |
| `users` | Admin user accounts |
| `activity_log` | System audit trail |
| `attendance` | Daily attendance records |
| `leave_requests` | Leave applications |

---

## 🎨 Tech Stack

- **Backend:** Python 3, Flask
- **Frontend:** Bootstrap 5, Font Awesome 6, Chart.js
- **Database:** SQLite
- **Fonts:** Google Fonts (Inter)
- **Auth:** Werkzeug password hashing + Flask sessions

---

Built for internship portfolios and placement demonstrations.
