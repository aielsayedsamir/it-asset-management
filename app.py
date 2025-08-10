#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
نظام إدارة الأصول التقنية
IT Asset Management System
"""

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import qrcode
import io
import base64
import os
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import json

from config import config, DEFAULT_CATEGORIES, DEFAULT_LOCATIONS

app = Flask(__name__)
config_name = os.environ.get('FLASK_CONFIG') or 'default'
app.config.from_object(config[config_name])
config[config_name].init_app(app)

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'يرجى تسجيل الدخول للوصول إلى هذه الصفحة'

# إنشاء مجلد الرفع إذا لم يكن موجوداً
os.makedirs(app.config.get('UPLOAD_FOLDER', 'static/uploads'), exist_ok=True)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# النماذج (Models)
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), default='user')  # admin, user
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assets = db.relationship('Asset', backref='category', lazy=True)

class Location(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    building = db.Column(db.String(100))
    floor = db.Column(db.String(50))
    room = db.Column(db.String(50))
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assets = db.relationship('Asset', backref='location', lazy=True)

class Supplier(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    contact_person = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    address = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assets = db.relationship('Asset', backref='supplier', lazy=True)

class Asset(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_tag = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    location_id = db.Column(db.Integer, db.ForeignKey('location.id'))
    supplier_id = db.Column(db.Integer, db.ForeignKey('supplier.id'))
    
    # معلومات الجهاز
    brand = db.Column(db.String(100))
    model = db.Column(db.String(100))
    serial_number = db.Column(db.String(100))
    purchase_date = db.Column(db.Date)
    purchase_cost = db.Column(db.Float)
    warranty_expiry = db.Column(db.Date)
    
    # الحالة
    status = db.Column(db.String(20), default='active')  # active, maintenance, retired, lost
    condition = db.Column(db.String(20), default='good')  # excellent, good, fair, poor
    
    # معلومات إضافية
    specifications = db.Column(db.Text)  # JSON format
    notes = db.Column(db.Text)
    image_path = db.Column(db.String(200))
    
    # تواريخ
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    # العلاقات
    maintenance_records = db.relationship('MaintenanceRecord', backref='asset', lazy=True)
    assignments = db.relationship('AssetAssignment', backref='asset', lazy=True)

class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(50), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(100))
    position = db.Column(db.String(100))
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assignments = db.relationship('AssetAssignment', backref='employee', lazy=True)

class AssetAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    assigned_date = db.Column(db.DateTime, default=datetime.utcnow)
    return_date = db.Column(db.DateTime)
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    assigned_by = db.Column(db.Integer, db.ForeignKey('user.id'))

class MaintenanceRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.Integer, db.ForeignKey('asset.id'), nullable=False)
    maintenance_type = db.Column(db.String(50), nullable=False)  # preventive, corrective, emergency
    description = db.Column(db.Text, nullable=False)
    maintenance_date = db.Column(db.DateTime, default=datetime.utcnow)
    cost = db.Column(db.Float)
    technician = db.Column(db.String(100))
    status = db.Column(db.String(20), default='completed')  # scheduled, in_progress, completed, cancelled
    next_maintenance = db.Column(db.Date)
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# الصفحات الرئيسية
@app.route('/')
def index():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))
    
    # إحصائيات سريعة
    total_assets = Asset.query.count()
    active_assets = Asset.query.filter_by(status='active').count()
    maintenance_assets = Asset.query.filter_by(status='maintenance').count()
    recent_assets = Asset.query.order_by(Asset.created_at.desc()).limit(5).all()
    
    # الصيانة المستحقة
    upcoming_maintenance = MaintenanceRecord.query.filter(
        MaintenanceRecord.next_maintenance <= datetime.now().date() + timedelta(days=30),
        MaintenanceRecord.status == 'scheduled'
    ).limit(5).all()
    
    return render_template('dashboard.html',
                         total_assets=total_assets,
                         active_assets=active_assets,
                         maintenance_assets=maintenance_assets,
                         recent_assets=recent_assets,
                         upcoming_maintenance=upcoming_maintenance)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('index'))
        else:
            flash('اسم المستخدم أو كلمة المرور غير صحيحة', 'error')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/assets')
@login_required
def assets():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    category_id = request.args.get('category', type=int)
    status = request.args.get('status', '')
    
    query = Asset.query
    
    if search:
        query = query.filter(
            db.or_(
                Asset.name.contains(search),
                Asset.asset_tag.contains(search),
                Asset.serial_number.contains(search)
            )
        )
    
    if category_id:
        query = query.filter_by(category_id=category_id)
    
    if status:
        query = query.filter_by(status=status)
    
    assets = query.paginate(page=page, per_page=20, error_out=False)
    categories = Category.query.all()
    
    return render_template('assets/list.html', assets=assets, categories=categories)

@app.route('/assets/add', methods=['GET', 'POST'])
@login_required
def add_asset():
    if request.method == 'POST':
        asset = Asset(
            asset_tag=request.form['asset_tag'],
            name=request.form['name'],
            description=request.form.get('description'),
            category_id=request.form['category_id'],
            location_id=request.form.get('location_id') or None,
            supplier_id=request.form.get('supplier_id') or None,
            brand=request.form.get('brand'),
            model=request.form.get('model'),
            serial_number=request.form.get('serial_number'),
            purchase_cost=float(request.form['purchase_cost']) if request.form.get('purchase_cost') else None,
            status=request.form.get('status', 'active'),
            condition=request.form.get('condition', 'good'),
            specifications=request.form.get('specifications'),
            notes=request.form.get('notes'),
            created_by=current_user.id
        )
        
        # معالجة التواريخ
        if request.form.get('purchase_date'):
            asset.purchase_date = datetime.strptime(request.form['purchase_date'], '%Y-%m-%d').date()
        
        if request.form.get('warranty_expiry'):
            asset.warranty_expiry = datetime.strptime(request.form['warranty_expiry'], '%Y-%m-%d').date()
        
        # معالجة رفع الصورة
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                filename = secure_filename(f"{asset.asset_tag}_{file.filename}")
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                asset.image_path = filename
        
        db.session.add(asset)
        db.session.commit()
        
        flash('تم إضافة الأصل بنجاح', 'success')
        return redirect(url_for('assets'))
    
    categories = Category.query.all()
    locations = Location.query.all()
    suppliers = Supplier.query.all()
    
    return render_template('assets/add.html', categories=categories, locations=locations, suppliers=suppliers)

@app.route('/assets/<int:id>')
@login_required
def view_asset(id):
    asset = Asset.query.get_or_404(id)
    maintenance_records = MaintenanceRecord.query.filter_by(asset_id=id).order_by(MaintenanceRecord.maintenance_date.desc()).all()
    assignments = AssetAssignment.query.filter_by(asset_id=id).order_by(AssetAssignment.assigned_date.desc()).all()
    
    return render_template('assets/view.html', asset=asset, maintenance_records=maintenance_records, assignments=assignments)

@app.route('/assets/<int:id>/qr')
@login_required
def asset_qr(id):
    asset = Asset.query.get_or_404(id)
    
    # إنشاء QR Code
    qr_data = {
        'asset_tag': asset.asset_tag,
        'name': asset.name,
        'url': url_for('view_asset', id=asset.id, _external=True)
    }
    
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(json.dumps(qr_data, ensure_ascii=False))
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # تحويل الصورة إلى base64
    img_buffer = io.BytesIO()
    img.save(img_buffer, format='PNG')
    img_buffer.seek(0)
    
    return send_file(img_buffer, mimetype='image/png', as_attachment=True, 
                     download_name=f'qr_{asset.asset_tag}.png')

@app.route('/assets/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_asset(id):
    asset = Asset.query.get_or_404(id)
    
    if request.method == 'POST':
        asset.name = request.form['name']
        asset.description = request.form.get('description')
        asset.category_id = request.form['category_id']
        asset.location_id = request.form.get('location_id') or None
        asset.supplier_id = request.form.get('supplier_id') or None
        asset.brand = request.form.get('brand')
        asset.model = request.form.get('model')
        asset.serial_number = request.form.get('serial_number')
        asset.status = request.form.get('status', 'active')
        asset.condition = request.form.get('condition', 'good')
        asset.specifications = request.form.get('specifications')
        asset.notes = request.form.get('notes')
        asset.updated_at = datetime.utcnow()
        
        # معالجة التواريخ
        if request.form.get('purchase_date'):
            asset.purchase_date = datetime.strptime(request.form['purchase_date'], '%Y-%m-%d').date()
        
        if request.form.get('warranty_expiry'):
            asset.warranty_expiry = datetime.strptime(request.form['warranty_expiry'], '%Y-%m-%d').date()
        
        # معالجة التكلفة
        if request.form.get('purchase_cost'):
            asset.purchase_cost = float(request.form['purchase_cost'])
        
        # معالجة رفع الصورة
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                filename = secure_filename(f"{asset.asset_tag}_{file.filename}")
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                asset.image_path = filename
        
        db.session.commit()
        flash('تم تحديث الأصل بنجاح', 'success')
        return redirect(url_for('view_asset', id=asset.id))
    
    categories = Category.query.all()
    locations = Location.query.all()
    suppliers = Supplier.query.all()
    
    return render_template('assets/edit.html', asset=asset, categories=categories, 
                         locations=locations, suppliers=suppliers)

@app.route('/assets/<int:id>/delete', methods=['DELETE'])
@login_required
def delete_asset(id):
    asset = Asset.query.get_or_404(id)
    
    try:
        # حذف الصورة إذا كانت موجودة
        if asset.image_path:
            image_path = os.path.join(app.config['UPLOAD_FOLDER'], asset.image_path)
            if os.path.exists(image_path):
                os.remove(image_path)
        
        db.session.delete(asset)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'تم حذف الأصل بنجاح'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': 'حدث خطأ أثناء الحذف'})

# صفحات الصيانة
@app.route('/maintenance')
@login_required
def maintenance_list():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    maintenance_type = request.args.get('maintenance_type', '')
    status = request.args.get('status', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    
    query = MaintenanceRecord.query
    
    if search:
        query = query.join(Asset).filter(
            db.or_(
                MaintenanceRecord.description.contains(search),
                Asset.name.contains(search),
                Asset.asset_tag.contains(search)
            )
        )
    
    if maintenance_type:
        query = query.filter_by(maintenance_type=maintenance_type)
    
    if status:
        query = query.filter_by(status=status)
    
    if date_from:
        date_from_obj = datetime.strptime(date_from, '%Y-%m-%d').date()
        query = query.filter(MaintenanceRecord.maintenance_date >= date_from_obj)
    
    if date_to:
        date_to_obj = datetime.strptime(date_to, '%Y-%m-%d').date()
        query = query.filter(MaintenanceRecord.maintenance_date <= date_to_obj)
    
    maintenance_records = query.order_by(MaintenanceRecord.maintenance_date.desc()).paginate(
        page=page, per_page=20, error_out=False)
    
    # إحصائيات
    completed_count = MaintenanceRecord.query.filter_by(status='completed').count()
    in_progress_count = MaintenanceRecord.query.filter_by(status='in_progress').count()
    scheduled_count = MaintenanceRecord.query.filter_by(status='scheduled').count()
    overdue_count = MaintenanceRecord.query.filter(
        MaintenanceRecord.next_maintenance < datetime.now().date(),
        MaintenanceRecord.status == 'scheduled'
    ).count()
    
    assets = Asset.query.filter_by(status='active').all()
    
    return render_template('maintenance/list.html', 
                         maintenance_records=maintenance_records,
                         completed_count=completed_count,
                         in_progress_count=in_progress_count,
                         scheduled_count=scheduled_count,
                         overdue_count=overdue_count,
                         assets=assets)

@app.route('/maintenance/add', methods=['POST'])
@login_required
def add_maintenance():
    maintenance = MaintenanceRecord(
        asset_id=request.form['asset_id'],
        maintenance_type=request.form['maintenance_type'],
        description=request.form['description'],
        technician=request.form.get('technician'),
        status=request.form.get('status', 'scheduled'),
        notes=request.form.get('notes'),
        created_by=current_user.id
    )
    
    # معالجة التاريخ
    if request.form.get('maintenance_date'):
        maintenance.maintenance_date = datetime.strptime(request.form['maintenance_date'], '%Y-%m-%dT%H:%M')
    
    # معالجة التكلفة
    if request.form.get('cost'):
        maintenance.cost = float(request.form['cost'])
    
    # معالجة تاريخ الصيانة القادمة
    if request.form.get('next_maintenance'):
        maintenance.next_maintenance = datetime.strptime(request.form['next_maintenance'], '%Y-%m-%d').date()
    
    db.session.add(maintenance)
    db.session.commit()
    
    flash('تم إضافة سجل الصيانة بنجاح', 'success')
    return redirect(url_for('maintenance_list'))

@app.route('/maintenance/<int:id>/complete', methods=['POST'])
@login_required
def complete_maintenance(id):
    maintenance = MaintenanceRecord.query.get_or_404(id)
    maintenance.status = 'completed'
    maintenance.maintenance_date = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'تم إكمال الصيانة بنجاح'})

# صفحات التقارير
@app.route('/reports')
@login_required
def reports():
    return render_template('reports/index.html')

@app.route('/reports/assets')
@login_required
def assets_report():
    # تقرير الأصول
    assets = Asset.query.all()
    
    # إحصائيات
    total_assets = len(assets)
    active_assets = len([a for a in assets if a.status == 'active'])
    maintenance_assets = len([a for a in assets if a.status == 'maintenance'])
    retired_assets = len([a for a in assets if a.status == 'retired'])
    
    # توزيع الأصول حسب الفئة
    categories_stats = db.session.query(
        Category.name, 
        db.func.count(Asset.id).label('count')
    ).join(Asset).group_by(Category.name).all()
    
    # الأصول الأكثر تكلفة
    expensive_assets = Asset.query.filter(Asset.purchase_cost.isnot(None)).order_by(
        Asset.purchase_cost.desc()).limit(10).all()
    
    return render_template('reports/assets.html',
                         assets=assets,
                         total_assets=total_assets,
                         active_assets=active_assets,
                         maintenance_assets=maintenance_assets,
                         retired_assets=retired_assets,
                         categories_stats=categories_stats,
                         expensive_assets=expensive_assets)

@app.route('/reports/maintenance')
@login_required
def maintenance_report():
    # تقرير الصيانة
    maintenance_records = MaintenanceRecord.query.all()
    
    # إحصائيات الصيانة
    total_maintenance = len(maintenance_records)
    completed_maintenance = len([m for m in maintenance_records if m.status == 'completed'])
    total_cost = sum([m.cost for m in maintenance_records if m.cost])
    
    # الصيانة حسب النوع
    maintenance_by_type = db.session.query(
        MaintenanceRecord.maintenance_type,
        db.func.count(MaintenanceRecord.id).label('count')
    ).group_by(MaintenanceRecord.maintenance_type).all()
    
    # الأصول الأكثر صيانة
    assets_maintenance_count = db.session.query(
        Asset.name,
        Asset.asset_tag,
        db.func.count(MaintenanceRecord.id).label('maintenance_count')
    ).join(MaintenanceRecord).group_by(Asset.id).order_by(
        db.func.count(MaintenanceRecord.id).desc()).limit(10).all()
    
    return render_template('reports/maintenance.html',
                         maintenance_records=maintenance_records,
                         total_maintenance=total_maintenance,
                         completed_maintenance=completed_maintenance,
                         total_cost=total_cost,
                         maintenance_by_type=maintenance_by_type,
                         assets_maintenance_count=assets_maintenance_count)

# تسجيل وحدة الإدارة
from admin import admin_bp
app.register_blueprint(admin_bp)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # إنشاء مستخدم افتراضي إذا لم يكن موجوداً
        if not User.query.first():
            admin = User(
                username='admin',
                email='admin@company.com',
                password_hash=generate_password_hash('admin123'),
                full_name='مدير النظام',
                role='admin'
            )
            db.session.add(admin)
            
            # إضافة فئات افتراضية
            for cat_data in DEFAULT_CATEGORIES:
                category = Category(**cat_data)
                db.session.add(category)
            
            # إضافة مواقع افتراضية
            for loc_data in DEFAULT_LOCATIONS:
                location = Location(**loc_data)
                db.session.add(location)
            
            db.session.commit()
    
    app.run(debug=True, host='0.0.0.0', port=5000)