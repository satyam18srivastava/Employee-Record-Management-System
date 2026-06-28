from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, send_file)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
import sqlite3, os, csv, io, datetime, json, shutil

app = Flask(__name__)
app.secret_key = 'hr_mgmt_secret_2024_secure_key'
UPLOAD_FOLDER = os.path.join('static', 'uploads')
ALLOWED_EXTENSIONS = {'png','jpg','jpeg','gif','webp'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

def get_db():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

def log_activity(action, details=""):
    try:
        conn = get_db()
        conn.execute("INSERT INTO activity_log (action,details,user) VALUES (?,?,?)",
                     (action, details, session.get('username','system')))
        conn.commit(); conn.close()
    except: pass

def allowed_file(fn):
    return '.' in fn and fn.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(f):
    @wraps(f)
    def dec(*a,**k):
        if 'user_id' not in session:
            flash('Please login first.','warning')
            return redirect(url_for('login'))
        return f(*a,**k)
    return dec

def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS employees(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id TEXT UNIQUE,
        name TEXT NOT NULL,
        email TEXT,
        gender TEXT DEFAULT 'Male',
        age INTEGER DEFAULT 25,
        department TEXT,
        designation TEXT DEFAULT 'Staff',
        salary REAL DEFAULT 0,
        phone TEXT,
        address TEXT,
        joining_date TEXT,
        status TEXT DEFAULT 'Active',
        attendance TEXT DEFAULT '0',
        leave_balance TEXT DEFAULT '12',
        notes TEXT,
        photo TEXT,
        performance_rating INTEGER DEFAULT 3,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        full_name TEXT DEFAULT 'Admin',
        role TEXT DEFAULT 'admin',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS activity_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action TEXT NOT NULL,
        details TEXT,
        user TEXT DEFAULT 'admin',
        timestamp TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS attendance(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id INTEGER,
        date TEXT,
        status TEXT DEFAULT 'Present',
        check_in TEXT,
        check_out TEXT
    );
    CREATE TABLE IF NOT EXISTS leave_requests(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id INTEGER,
        leave_type TEXT,
        start_date TEXT,
        end_date TEXT,
        reason TEXT,
        status TEXT DEFAULT 'Pending',
        applied_on TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    if not conn.execute("SELECT id FROM users WHERE username='admin'").fetchone():
        conn.execute("INSERT INTO users(username,password,full_name,role) VALUES(?,?,?,?)",
                     ('admin', generate_password_hash('admin123'), 'System Administrator','admin'))
    conn.commit(); conn.close()

@app.route('/', methods=['GET','POST'])
def login():
    if 'user_id' in session: return redirect(url_for('dashboard'))
    if request.method == 'POST':
        u = request.form.get('username','').strip()
        p = request.form.get('password','')
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=?",(u,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password'],p):
            session.update({'user_id':user['id'],'username':user['username'],
                            'full_name':user['full_name'],'role':user['role']})
            log_activity("Login", f"User '{u}' logged in")
            flash(f'Welcome back, {user["full_name"]}!','success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials.','danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    log_activity("Logout", f"User '{session.get('username')}' logged out")
    session.clear()
    flash('Logged out successfully.','info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) as c FROM employees").fetchone()['c']
    active = conn.execute("SELECT COUNT(*) as c FROM employees WHERE status='Active'").fetchone()['c']
    inactive = conn.execute("SELECT COUNT(*) as c FROM employees WHERE status='Inactive'").fetchone()['c']
    dept_count = conn.execute("SELECT COUNT(DISTINCT department) as c FROM employees WHERE department IS NOT NULL").fetchone()['c']
    dept_data = conn.execute("SELECT department, COUNT(*) as cnt FROM employees GROUP BY department ORDER BY cnt DESC").fetchall()
    recent_emp = conn.execute("SELECT * FROM employees ORDER BY id DESC LIMIT 5").fetchall()
    activities = conn.execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT 10").fetchall()
    salary_data = conn.execute("""SELECT
        SUM(CASE WHEN CAST(salary AS REAL)<30000 THEN 1 ELSE 0 END) as below30,
        SUM(CASE WHEN CAST(salary AS REAL) BETWEEN 30000 AND 60000 THEN 1 ELSE 0 END) as mid,
        SUM(CASE WHEN CAST(salary AS REAL)>60000 THEN 1 ELSE 0 END) as above60
        FROM employees""").fetchone()
    monthly = list(reversed(conn.execute("""SELECT strftime('%Y-%m',joining_date) as month, COUNT(*) as cnt
        FROM employees WHERE joining_date IS NOT NULL GROUP BY month ORDER BY month DESC LIMIT 6""").fetchall()))
    pending_leaves = conn.execute("SELECT COUNT(*) as c FROM leave_requests WHERE status='Pending'").fetchone()['c']
    conn.close()
    return render_template('dashboard.html',
        total=total,active=active,inactive=inactive,dept_count=dept_count,
        dept_data=dept_data,recent_emp=recent_emp,activities=activities,
        salary_data=salary_data,pending_leaves=pending_leaves,
        dept_labels=json.dumps([r['department'] or 'N/A' for r in dept_data]),
        dept_counts=json.dumps([r['cnt'] for r in dept_data]),
        monthly_labels=json.dumps([r['month'] or '' for r in monthly]),
        monthly_counts=json.dumps([r['cnt'] for r in monthly]))

@app.route('/view_employee')
@login_required
def view_employee():
    conn = get_db()
    search=request.args.get('search',''); dept=request.args.get('department','')
    status=request.args.get('status',''); sort=request.args.get('sort','id')
    order=request.args.get('order','ASC'); page=max(1,int(request.args.get('page',1)))
    per_page=10
    if sort not in ['id','name','department','salary','joining_date','status']: sort='id'
    if order not in ['ASC','DESC']: order='ASC'
    conds,params=[],[]
    if search:
        conds.append("(name LIKE ? OR email LIKE ? OR employee_id LIKE ? OR phone LIKE ?)")
        params+=[f'%{search}%']*4
    if dept: conds.append("department=?"); params.append(dept)
    if status: conds.append("status=?"); params.append(status)
    where=("WHERE "+" AND ".join(conds)) if conds else ""
    total_records=conn.execute(f"SELECT COUNT(*) as c FROM employees {where}",params).fetchone()['c']
    total_pages=max(1,(total_records+per_page-1)//per_page)
    employees=conn.execute(f"SELECT * FROM employees {where} ORDER BY {sort} {order} LIMIT ? OFFSET ?",
                           params+[per_page,(page-1)*per_page]).fetchall()
    departments=conn.execute("SELECT DISTINCT department FROM employees WHERE department IS NOT NULL ORDER BY department").fetchall()
    conn.close()
    return render_template('view_employee.html',employees=employees,search=search,dept=dept,
        status=status,sort=sort,order=order,page=page,total_pages=total_pages,
        total_records=total_records,departments=departments)

@app.route('/add_employee', methods=['GET','POST'])
@login_required
def add_employee():
    if request.method=='POST':
        conn=get_db(); emp_id=request.form.get('employee_id','').strip()
        if emp_id and conn.execute("SELECT id FROM employees WHERE employee_id=?",(emp_id,)).fetchone():
            conn.close(); flash(f'Employee ID "{emp_id}" already exists!','danger')
            return render_template('add_employee.html',form=request.form)
        photo=None
        if 'photo' in request.files:
            f=request.files['photo']
            if f and f.filename and allowed_file(f.filename):
                fn=secure_filename(f.filename); fn=f"{emp_id or 'emp'}_{fn}"
                f.save(os.path.join(app.config['UPLOAD_FOLDER'],fn)); photo=fn
        if not emp_id:
            row=conn.execute("SELECT MAX(id) as m FROM employees").fetchone()
            emp_id=f"EMP{(row['m'] or 0)+1:04d}"
        conn.execute("""INSERT INTO employees(employee_id,name,email,gender,age,department,designation,
             salary,phone,address,joining_date,status,attendance,leave_balance,notes,photo,performance_rating)
             VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(
            emp_id,request.form.get('name','').strip(),request.form.get('email','').strip(),
            request.form.get('gender','Male'),request.form.get('age',25),
            request.form.get('department','').strip(),request.form.get('designation','').strip(),
            request.form.get('salary',0),request.form.get('phone','').strip(),
            request.form.get('address','').strip(),request.form.get('joining_date',''),
            request.form.get('status','Active'),request.form.get('attendance','0'),
            request.form.get('leave_balance','12'),request.form.get('notes','').strip(),
            photo,request.form.get('performance_rating',3)))
        conn.commit(); name=request.form.get('name',''); conn.close()
        log_activity("Add Employee",f"Added '{name}' ({emp_id})")
        flash(f'Employee {name} added successfully!','success')
        return redirect(url_for('view_employee'))
    return render_template('add_employee.html',form={})

@app.route('/edit_employee/<int:id>', methods=['GET','POST'])
@login_required
def edit_employee(id):
    conn=get_db()
    if request.method=='POST':
        emp_id_new=request.form.get('employee_id','').strip()
        dup=conn.execute("SELECT id FROM employees WHERE employee_id=? AND id!=?",(emp_id_new,id)).fetchone()
        if dup:
            emp=conn.execute("SELECT * FROM employees WHERE id=?",(id,)).fetchone(); conn.close()
            flash(f'Employee ID "{emp_id_new}" is taken!','danger')
            return render_template('edit_employee.html',employee=emp,form=request.form)
        photo_path=request.form.get('existing_photo')
        if 'photo' in request.files:
            f=request.files['photo']
            if f and f.filename and allowed_file(f.filename):
                fn=secure_filename(f.filename); fn=f"{emp_id_new}_{fn}"
                f.save(os.path.join(app.config['UPLOAD_FOLDER'],fn)); photo_path=fn
        conn.execute("""UPDATE employees SET employee_id=?,name=?,email=?,gender=?,age=?,
            department=?,designation=?,salary=?,phone=?,address=?,joining_date=?,status=?,
            attendance=?,leave_balance=?,notes=?,photo=?,performance_rating=? WHERE id=?""",(
            emp_id_new,request.form.get('name',''),request.form.get('email',''),
            request.form.get('gender','Male'),request.form.get('age',25),
            request.form.get('department',''),request.form.get('designation',''),
            request.form.get('salary',0),request.form.get('phone',''),
            request.form.get('address',''),request.form.get('joining_date',''),
            request.form.get('status','Active'),request.form.get('attendance','0'),
            request.form.get('leave_balance','12'),request.form.get('notes',''),
            photo_path,request.form.get('performance_rating',3),id))
        conn.commit(); name=request.form.get('name',''); conn.close()
        log_activity("Edit Employee",f"Updated ID {id} '{name}'")
        flash(f'Employee {name} updated!','success')
        return redirect(url_for('view_employee'))
    emp=conn.execute("SELECT * FROM employees WHERE id=?",(id,)).fetchone(); conn.close()
    if not emp: flash('Employee not found.','danger'); return redirect(url_for('view_employee'))
    return render_template('edit_employee.html',employee=emp,form=dict(emp))

@app.route('/delete/<int:id>', methods=['POST'])
@login_required
def delete_employee(id):
    conn=get_db()
    emp=conn.execute("SELECT name,employee_id FROM employees WHERE id=?",(id,)).fetchone()
    if emp:
        conn.execute("DELETE FROM employees WHERE id=?",(id,)); conn.commit()
        log_activity("Delete Employee",f"Deleted '{emp['name']}' ({emp['employee_id']})")
        flash(f'Employee {emp["name"]} deleted.','success')
    conn.close()
    return redirect(url_for('view_employee'))

@app.route('/employee/<int:id>')
@login_required
def employee_profile(id):
    conn=get_db()
    emp=conn.execute("SELECT * FROM employees WHERE id=?",(id,)).fetchone()
    if not emp: flash('Employee not found.','danger'); conn.close(); return redirect(url_for('view_employee'))
    att=conn.execute("SELECT * FROM attendance WHERE employee_id=? ORDER BY date DESC LIMIT 10",(id,)).fetchall()
    leaves=conn.execute("SELECT * FROM leave_requests WHERE employee_id=? ORDER BY id DESC LIMIT 5",(id,)).fetchall()
    conn.close()
    return render_template('employee_profile.html',emp=emp,attendance=att,leaves=leaves)

@app.route('/attendance')
@login_required
def attendance():
    conn=get_db()
    date_filter=request.args.get('date',datetime.date.today().isoformat())
    records=conn.execute("""SELECT a.*,e.name,e.employee_id,e.department
        FROM attendance a JOIN employees e ON a.employee_id=e.id
        WHERE a.date=? ORDER BY e.name""",(date_filter,)).fetchall()
    employees=conn.execute("SELECT id,name,employee_id,department FROM employees WHERE status='Active' ORDER BY name").fetchall()
    conn.close()
    return render_template('attendance.html',records=records,employees=employees,date_filter=date_filter)

@app.route('/attendance/mark', methods=['POST'])
@login_required
def mark_attendance():
    eid=request.form.get('employee_id'); date=request.form.get('date',datetime.date.today().isoformat())
    status=request.form.get('status','Present'); ci=request.form.get('check_in',''); co=request.form.get('check_out','')
    conn=get_db()
    ex=conn.execute("SELECT id FROM attendance WHERE employee_id=? AND date=?",(eid,date)).fetchone()
    if ex: conn.execute("UPDATE attendance SET status=?,check_in=?,check_out=? WHERE id=?",(status,ci,co,ex['id']))
    else: conn.execute("INSERT INTO attendance(employee_id,date,status,check_in,check_out) VALUES(?,?,?,?,?)",(eid,date,status,ci,co))
    conn.commit(); conn.close()
    flash('Attendance marked!','success')
    return redirect(url_for('attendance',date=date))

@app.route('/leaves')
@login_required
def leaves():
    conn=get_db(); status_filter=request.args.get('status','')
    q="SELECT l.*,e.name,e.employee_id,e.department FROM leave_requests l JOIN employees e ON l.employee_id=e.id"
    params=[]
    if status_filter: q+=" WHERE l.status=?"; params.append(status_filter)
    q+=" ORDER BY l.id DESC"
    records=conn.execute(q,params).fetchall()
    employees=conn.execute("SELECT id,name,employee_id FROM employees WHERE status='Active' ORDER BY name").fetchall()
    conn.close()
    return render_template('leaves.html',records=records,employees=employees,status_filter=status_filter)

@app.route('/leaves/apply', methods=['POST'])
@login_required
def apply_leave():
    conn=get_db()
    conn.execute("INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,reason) VALUES(?,?,?,?,?)",(
        request.form.get('employee_id'),request.form.get('leave_type'),
        request.form.get('start_date'),request.form.get('end_date'),request.form.get('reason','')))
    conn.commit(); conn.close()
    flash('Leave request submitted!','success')
    return redirect(url_for('leaves'))

@app.route('/leaves/update/<int:id>', methods=['POST'])
@login_required
def update_leave(id):
    status=request.form.get('status'); conn=get_db()
    conn.execute("UPDATE leave_requests SET status=? WHERE id=?",(status,id)); conn.commit(); conn.close()
    flash(f'Leave {status.lower()}.','success')
    return redirect(url_for('leaves'))

@app.route('/payroll')
@login_required
def payroll():
    conn=get_db()
    employees=conn.execute("SELECT * FROM employees WHERE status='Active' ORDER BY name").fetchall()
    total=conn.execute("SELECT SUM(CAST(salary AS REAL)) as s FROM employees WHERE status='Active'").fetchone()['s'] or 0
    avg=conn.execute("SELECT AVG(CAST(salary AS REAL)) as a FROM employees WHERE status='Active'").fetchone()['a'] or 0
    dept=conn.execute("SELECT department,SUM(CAST(salary AS REAL)) as total,COUNT(*) as cnt FROM employees WHERE status='Active' GROUP BY department ORDER BY total DESC").fetchall()
    conn.close()
    return render_template('payroll.html',employees=employees,total_payroll=total,avg_salary=avg,dept_payroll=dept)

@app.route('/export/csv')
@login_required
def export_csv():
    conn=get_db(); employees=conn.execute("SELECT * FROM employees ORDER BY id").fetchall(); conn.close()
    out=io.StringIO(); w=csv.writer(out)
    w.writerow(['ID','Employee ID','Name','Email','Gender','Age','Department','Designation',
                'Salary','Phone','Address','Joining Date','Status','Attendance','Leave Balance','Notes'])
    for e in employees:
        w.writerow([e['id'],e['employee_id'],e['name'],e['email'],e['gender'],e['age'],
                    e['department'],e['designation'],e['salary'],e['phone'],e['address'],
                    e['joining_date'],e['status'],e['attendance'],e['leave_balance'],e['notes']])
    out.seek(0); log_activity("Export CSV","Exported employee data")
    return send_file(io.BytesIO(out.getvalue().encode()),mimetype='text/csv',as_attachment=True,
                     download_name=f'employees_{datetime.date.today()}.csv')

@app.route('/import/csv', methods=['POST'])
@login_required
def import_csv():
    if 'csv_file' not in request.files: flash('No file.','danger'); return redirect(url_for('view_employee'))
    f=request.files['csv_file']
    if not f.filename.endswith('.csv'): flash('Upload a CSV.','danger'); return redirect(url_for('view_employee'))
    stream=io.StringIO(f.stream.read().decode('utf-8')); reader=csv.DictReader(stream)
    conn=get_db(); added=0
    for row in reader:
        try:
            eid=row.get('Employee ID','').strip()
            if eid and conn.execute("SELECT id FROM employees WHERE employee_id=?",(eid,)).fetchone(): continue
            conn.execute("INSERT INTO employees(employee_id,name,email,gender,age,department,designation,salary,phone,address,joining_date,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid,row.get('Name',''),row.get('Email',''),row.get('Gender','Male'),row.get('Age',25),
                 row.get('Department',''),row.get('Designation',''),row.get('Salary',0),
                 row.get('Phone',''),row.get('Address',''),row.get('Joining Date',''),row.get('Status','Active')))
            added+=1
        except: continue
    conn.commit(); conn.close(); log_activity("Import CSV",f"Imported {added} employees")
    flash(f'Imported {added} employees!','success')
    return redirect(url_for('view_employee'))

@app.route('/backup')
@login_required
def backup():
    log_activity("Backup","DB backup downloaded")
    return send_file('database.db',as_attachment=True,download_name=f'hr_backup_{datetime.date.today()}.db')

@app.route('/restore', methods=['POST'])
@login_required
def restore():
    if 'db_file' not in request.files: flash('No file.','danger'); return redirect(url_for('dashboard'))
    f=request.files['db_file']
    if not f.filename.endswith('.db'): flash('Upload a .db file.','danger'); return redirect(url_for('dashboard'))
    shutil.copy('database.db','database.db.bak'); f.save('database.db')
    log_activity("Restore","DB restored"); flash('Database restored!','success')
    return redirect(url_for('dashboard'))

@app.route('/settings', methods=['GET','POST'])
@login_required
def settings():
    conn=get_db()
    if request.method=='POST':
        fn=request.form.get('full_name','').strip(); op=request.form.get('old_password',''); np=request.form.get('new_password','')
        user=conn.execute("SELECT * FROM users WHERE id=?",(session['user_id'],)).fetchone()
        if np:
            if not check_password_hash(user['password'],op):
                flash('Current password incorrect.','danger'); conn.close()
                return render_template('settings.html',user=user)
            conn.execute("UPDATE users SET full_name=?,password=? WHERE id=?",(fn,generate_password_hash(np),session['user_id']))
        else:
            conn.execute("UPDATE users SET full_name=? WHERE id=?",(fn,session['user_id']))
        conn.commit(); session['full_name']=fn; flash('Settings updated!','success')
    user=conn.execute("SELECT * FROM users WHERE id=?",(session['user_id'],)).fetchone(); conn.close()
    return render_template('settings.html',user=user)

@app.route('/api/stats')
@login_required
def api_stats():
    conn=get_db()
    data={'total':conn.execute("SELECT COUNT(*) as c FROM employees").fetchone()['c'],
          'active':conn.execute("SELECT COUNT(*) as c FROM employees WHERE status='Active'").fetchone()['c'],
          'inactive':conn.execute("SELECT COUNT(*) as c FROM employees WHERE status='Inactive'").fetchone()['c'],
          'departments':conn.execute("SELECT COUNT(DISTINCT department) as c FROM employees").fetchone()['c']}
    conn.close(); return jsonify(data)

@app.errorhandler(404)
def not_found(e): return render_template('404.html'), 404

if __name__=='__main__':
    init_db(); app.run(debug=True)
