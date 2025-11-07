import csv
from tracemalloc import start
from flask import Blueprint, render_template, request, redirect, send_from_directory, url_for, flash, jsonify, make_response, abort
from flask_login import login_user, logout_user, login_required, current_user
from functools import wraps
import pdfkit
from sqlalchemy import and_, func
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime, timedelta
from decimal import Decimal
import json
from app import db
from app.models import *
from app.forms import *
from app.script.rg90_validacion_compras import validar_linea
from app.script.rg90_validacion_ventas import validar_lineav
from app.utils import *
from flask import send_file
from io import BytesIO
import pandas as pd
from app.pdf_utils import render_pdf_from_template
from app.utils_pdf_reportes import render_pdf_template
from generar_archivo_rg90_ventas import generar_archivo_rg90_ventas
from generar_archivo_rg90_compras import generar_archivo_rg90_compras

# Configuración global para wkhtmltopdf
WKHTMLTOPDF_PATH = r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"

main_bp = Blueprint('main', __name__)

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return abort(403)
            if hasattr(current_user, 'role') and current_user.role and current_user.role.name.lower() == 'admin':
                return f(*args, **kwargs)
            if not hasattr(current_user, 'role') or not current_user.role or current_user.role.name.lower() not in [r.lower() for r in roles]:
                return abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@main_bp.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    return render_template('index.html')

@main_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data) and user.is_active:
            login_user(user)
            next_page = request.args.get('next')
            flash(f'Bienvenido, {user.first_name}!', 'success')
            # Si el usuario es cajero y no tiene caja abierta, redirigir a apertura de caja
            print(f"[DEBUG] Usuario logueado: {user.username}, rol: {user.role.name if user.role else 'Sin rol'}")
            if user.role and user.role.name == 'cajero':
                from app.models import CashSession
                session = CashSession.query.filter_by(user_id=user.id, status='open').first()
                print(f"[DEBUG] Caja abierta encontrada para cajero: {session}")
                if not session:
                    print("[DEBUG] Redirigiendo a apertura de caja")
                    return redirect(url_for('box.open_cash'))
                else:
                    print("[DEBUG] Ya tiene caja abierta, va al dashboard")
            return redirect(next_page) if next_page else redirect(url_for('main.dashboard'))
        else:
            flash('Usuario o contraseña incorrectos', 'error')
    return render_template('login.html', form=form)

@main_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Sesión cerrada correctamente', 'info')
    return redirect(url_for('main.index'))

@main_bp.route('/dashboard')
@login_required
def dashboard():
    # Use UTC date to match other cash routes and avoid timezone inconsistencies
    today = datetime.utcnow().date()
    today_sales = Sale.query.filter(
        Sale.sale_date >= today,
        Sale.status == 'completed'
    ).all()
    today_revenue = sum(sale.total for sale in today_sales)

    low_stock_products = Product.query.filter(
        Product.stock_current <= Product.stock_min,
        Product.is_active == True
    ).limit(5).all()

    recent_sales = Sale.query.filter_by(status='completed').order_by(
        Sale.created_at.desc()
    ).limit(10).all()

    return render_template('dashboard.html',
                           today_sales_count=len(today_sales),
                           today_revenue=today_revenue,
                           low_stock_products=low_stock_products,
                           recent_sales=recent_sales,
                           moment=datetime.now())

# Customers
@main_bp.route('/customers')
@login_required
def customers_list():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    query = Customer.query
    if search:
        query = query.filter(Customer.name.contains(search))
    customers = query.order_by(Customer.name).paginate(page=page, per_page=20, error_out=False)
    return render_template('customers/list.html', customers=customers, search=search)

@main_bp.route('/customers/new', methods=['GET', 'POST'])
@login_required
def customers_new():
    form = CustomerForm()
    if form.validate_on_submit():
        customer = Customer(
            name=form.name.data,
            ruc=form.ruc.data,
            phone=form.phone.data,
            address=form.address.data,
            email=form.email.data,
            is_active=form.is_active.data
        )
        db.session.add(customer)
        db.session.commit()
        flash('Cliente creado exitosamente', 'success')
        return redirect(url_for('main.customers_list'))
    return render_template('customers/form.html', form=form, title='Nuevo Cliente')

@main_bp.route('/customers/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def customers_edit(id):
    customer = Customer.query.get_or_404(id)
    form = CustomerForm(obj=customer)
    if form.validate_on_submit():
        form.populate_obj(customer)
        db.session.commit()
        flash('Cliente actualizado exitosamente', 'success')
        return redirect(url_for('main.customers_list'))
    return render_template('customers/form.html', form=form, title='Editar Cliente')

# Suppliers
@main_bp.route('/suppliers')
@login_required
def suppliers_list():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    query = Supplier.query
    if search:
        query = query.filter(Supplier.name.contains(search))
    suppliers = query.order_by(Supplier.name).paginate(page=page, per_page=20, error_out=False)
    return render_template('suppliers/list.html', suppliers=suppliers, search=search)

@main_bp.route('/suppliers/new', methods=['GET', 'POST'])
@login_required
def suppliers_new():
    form = SupplierForm()
    if form.validate_on_submit():
        supplier = Supplier(
            name=form.name.data,
            ruc=form.ruc.data,
            phone=form.phone.data,
            address=form.address.data,
            email=form.email.data,
            contact_person=form.contact_person.data,
            is_active=form.is_active.data
        )
        db.session.add(supplier)
        db.session.commit()
        flash('Proveedor creado exitosamente', 'success')
        return redirect(url_for('main.suppliers_list'))
    return render_template('suppliers/form.html', form=form, title='Nuevo Proveedor')

@main_bp.route('/suppliers/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def suppliers_edit(id):
    supplier = Supplier.query.get_or_404(id)
    form = SupplierForm(obj=supplier)
    if form.validate_on_submit():
        form.populate_obj(supplier)
        db.session.commit()
        flash('Proveedor actualizado exitosamente', 'success')
        return redirect(url_for('main.suppliers_list'))
    return render_template('suppliers/form.html', form=form, title='Editar Proveedor')

# Products
@main_bp.route('/products')
@login_required
def products_list():
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '')
    category_id = request.args.get('category', type=int)

    query = Product.query
    if search:
        query = query.filter(db.or_(Product.name.contains(search), Product.code.contains(search)))
    if category_id:
        query = query.filter_by(category_id=category_id)

    products = query.order_by(Product.name).paginate(page=page, per_page=20, error_out=False)
    categories = Category.query.filter_by(is_active=True).all()
    return render_template('products/list.html',
                           products=products,
                           categories=categories,
                           search=search,
                           selected_category=category_id)

@main_bp.route('/products/new', methods=['GET', 'POST'])
@login_required
def products_new():
    form = ProductForm()
    if form.validate_on_submit():
        product = Product(
            code=form.code.data,
            name=form.name.data,
            description=form.description.data,
            category_id=form.category_id.data,
            unit=form.unit.data,
            cost_price=form.cost_price.data,
            sale_price=form.sale_price.data,
            iva_type=form.iva_type.data,
            stock_current=form.stock_current.data,
            stock_min=form.stock_min.data,
            stock_max=form.stock_max.data,
            is_active=form.is_active.data
        )
        db.session.add(product)
        db.session.commit()
        flash('Producto creado exitosamente', 'success')
        return redirect(url_for('main.products_list'))
    return render_template('products/form.html', form=form, title='Nuevo Producto')

@main_bp.route('/products/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def products_edit(id):
    product = Product.query.get_or_404(id)
    form = ProductForm(obj=product)
    if form.validate_on_submit():
        form.populate_obj(product)
        db.session.commit()
        flash('Producto actualizado exitosamente', 'success')
        return redirect(url_for('main.products_list'))
    return render_template('products/form.html', form=form, title='Editar Producto')

# Sales
# 📄 Listado de ventas
@main_bp.route('/sales')
@login_required
def sales_list():
    page = request.args.get('page', 1, type=int)
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    query = Sale.query.filter_by(status='completed')
    if start_date:
        query = query.filter(Sale.sale_date >= datetime.strptime(start_date, '%Y-%m-%d'))
    if end_date:
        query = query.filter(Sale.sale_date <= datetime.strptime(end_date, '%Y-%m-%d'))
    sales = query.order_by(Sale.sale_date.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('sales/list.html', sales=sales)

# 🧾 Formulario y creación de nueva venta
@main_bp.route('/sales/new', methods=['GET', 'POST'])
@login_required
def sales_new():
    if request.method == 'POST':
        if request.is_json:
            data = request.get_json()
            try:
                print('---[BACKEND] POST /sales/new ---')
                print('Datos recibidos:', data)
                empresa = Empresa.query.first()
                if not empresa:
                    print('Error: Datos de empresa no configurados')
                    return jsonify({'error': 'Datos de empresa no configurados'}), 500

                order_id = data.get('order_id')
                if order_id:
                    print(f'Eliminando pedido con order_id={order_id}')
                    order = Order.query.get(order_id)
                    if order:
                        db.session.delete(order)
                        db.session.commit()
                        print('Pedido eliminado')

                last_sale = Sale.query.order_by(Sale.id.desc()).first()
                next_number = 1
                if last_sale:
                    try:
                        next_number = int(last_sale.document_number) + 1
                    except:
                        next_number = 1
                document_number = f"{next_number:07d}"
                print('Número de factura generado:', document_number)

                sale = Sale(
                    customer_id=data.get('customer_id') or None,
                    user_id=current_user.id,
                    empresa_id=empresa.id,
                    sale_condition='contado',
                    currency=empresa.moneda,
                    establishment=empresa.establecimiento,
                    issue_point=empresa.punto_expedicion,
                    document_number=document_number,
                    timbrado_numero=empresa.timbrado_numero,
                    notes=data.get('notes', ''),
                    status='completed'
                )
                db.session.add(sale)
                db.session.flush()

                subtotal = Decimal('0')
                iva_5 = Decimal('0')
                iva_10 = Decimal('0')

                for item in data.get('items', []):
                    print('Procesando item:', item)
                    product = Product.query.get(item['product_id'])
                    if not product:
                        print('Error: Producto no encontrado')
                        return jsonify({'error': 'Producto no encontrado'}), 400

                    quantity = int(item['quantity'])
                    unit_price = Decimal(str(item['unit_price']))
                    item_subtotal = quantity * unit_price

                    detail = SaleDetail(
                        sale_id=sale.id,
                        product_id=product.id,
                        quantity=quantity,
                        unit_price=unit_price,
                        subtotal=item_subtotal,
                        iva_type=product.iva_type
                    )
                    db.session.add(detail)

                    product.stock_current -= quantity

                    subtotal += item_subtotal
                    if product.iva_type == '5':
                        iva_5 += calculate_iva(item_subtotal, '5')
                    elif product.iva_type == '10':
                        iva_10 += calculate_iva(item_subtotal, '10')

                total = subtotal
                print('Subtotal:', subtotal, 'IVA 5:', iva_5, 'IVA 10:', iva_10, 'Total:', total)

                sale.subtotal = subtotal
                sale.iva_5 = iva_5
                sale.iva_10 = iva_10
                sale.total = total

                # Registrar movimientos de caja según el desglose de pagos (efectivo/tarjeta/transferencia)
                cash_session = CashSession.query.filter_by(user_id=current_user.id, status='open').order_by(CashSession.opening_time.desc()).first()
                cash_session_id = cash_session.id if cash_session else None

                pagos = data.get('payment_breakdown', {}) or {}
                efectivo = float(pagos.get('efectivo', 0))
                tarjeta = float(pagos.get('tarjeta', 0))
                transferencia = float(pagos.get('transferencia', 0))

                # Guardar método(s) de pago en el registro de la venta para referencia
                paid_methods = []
                if efectivo > 0:
                    paid_methods.append('efectivo')
                if tarjeta > 0:
                    paid_methods.append('tarjeta')
                if transferencia > 0:
                    paid_methods.append('transferencia')
                sale.payment_method = ','.join(paid_methods) if paid_methods else 'efectivo'

                # Registrar movimientos por cada método de pago (auxiliares, no afectan caja) para poder calcular 'vuelto' en la factura
                if efectivo > 0:
                    db.session.add(CashMovement(
                        type='ingreso',
                        amount=efectivo,
                        payment_method='efectivo',
                        cash_chica=False,
                        description=f'Pago efectivo - Factura {sale.establishment}-{sale.issue_point}-{sale.document_number}',
                        reference_type='sale',
                        reference_id=sale.id,
                        user_id=current_user.id,
                        cash_session_id=cash_session_id
                    ))
                if tarjeta > 0:
                    db.session.add(CashMovement(
                        type='ingreso',
                        amount=tarjeta,
                        payment_method='tarjeta',
                        cash_chica=False,
                        description=f'Pago tarjeta - Factura {sale.establishment}-{sale.issue_point}-{sale.document_number}',
                        reference_type='sale',
                        reference_id=sale.id,
                        user_id=current_user.id,
                        cash_session_id=cash_session_id
                    ))
                if transferencia > 0:
                    db.session.add(CashMovement(
                        type='ingreso',
                        amount=transferencia,
                        payment_method='transferencia',
                        cash_chica=False,
                        description=f'Pago transferencia - Factura {sale.establishment}-{sale.issue_point}-{sale.document_number}',
                        reference_type='sale',
                        reference_id=sale.id,
                        user_id=current_user.id,
                        cash_session_id=cash_session_id
                    ))

                # Registrar un único movimiento de ingreso por el TOTAL de la venta (afecta caja)
                db.session.add(CashMovement(
                    type='ingreso',
                    amount=total,
                    payment_method='venta',
                    cash_chica=True,
                    description=f'Venta - Factura {sale.establishment}-{sale.issue_point}-{sale.document_number}',
                    reference_type='sale',
                    reference_id=sale.id,
                    user_id=current_user.id,
                    cash_session_id=cash_session_id
                ))

                # Calcular el vuelto REAL usando los datos de pago recibidos
                total_pagado = efectivo + tarjeta + transferencia
                vuelto = max(0, total_pagado - float(sale.total))

                # No registrar movimiento de egreso por 'vuelto' (no deseado por el usuario)
                # Seguimos calculando el 'vuelto' y lo devolvemos en la respuesta, pero no lo persistimos
                db.session.commit()
                print('Movimientos de caja guardados')

                invoice_number = f"{sale.establishment}-{sale.issue_point}-{sale.document_number}"
                print('Retornando JSON:', {'success': True, 'sale_id': sale.id, 'invoice_number': invoice_number, 'vuelto': vuelto})

                return jsonify({
                    'success': True,
                    'sale_id': sale.id,
                    'invoice_number': invoice_number,
                    'vuelto': vuelto
                })

            except Exception as e:
                db.session.rollback()
                print('Error al guardar la venta:', str(e))
                return jsonify({'error': f'Error al guardar la venta: {str(e)}'}), 500
    # GET: cargar formulario con datos
    empresa = Empresa.query.first()
    products = Product.query.filter_by(is_active=True).all()

    product_list = [{
        'id': p.id,
        'code': p.code,
        'name': p.name,
        'sale_price': float(p.sale_price),
        'stock_current': p.stock_current,
        'iva_type': p.iva_type
    } for p in products]

    return render_template(
        'sales/form.html',
        empresa=empresa,
        products=products,
        product_list=product_list,
        prefill_items=[],  # Siempre pasar lista vacía
        prefill_customer=None  # Siempre pasar None
    )

# 📄 PDF de venta
@main_bp.route('/facturacion/pdf/<int:id>')
@login_required
def imprimir_factura(id):
    from decimal import Decimal
    sale = Sale.query.get_or_404(id)
    empresa = Empresa.query.first()

    # Calcular IVA
    iva_10 = 0
    iva_5 = 0
    iva_exento = 0
    for detalle in sale.details:
        subtotal = float(detalle.subtotal)
        tipo_iva = detalle.iva_type
        if tipo_iva == "10":
            iva_10 += round(subtotal / 11, 2)
        elif tipo_iva == "5":
            iva_5 += round(subtotal / 21, 2)
        else:
            iva_exento += subtotal

    cliente = sale.customer

    # Obtener todos los movimientos de caja relacionados a la venta
    all_movimientos = CashMovement.query.filter_by(reference_type='sale', reference_id=sale.id).all()

    # Intentar usar los movimientos que representan pagos por método
    payment_movimientos = [m for m in all_movimientos if getattr(m, 'payment_method', '') != 'venta' and getattr(m, 'type', '') == 'ingreso']

    # Si no hay movimientos por método (compatibilidad hacia atrás), caer
    # atrás a los ingresos disponibles (incluye el movimiento 'venta')
    if payment_movimientos:
        movimientos = payment_movimientos
    else:
        movimientos = [m for m in all_movimientos if getattr(m, 'type', '') == 'ingreso']

    # Calcular total pagado desde los movimientos seleccionados
    total_pagado = sum([float(m.amount) for m in movimientos])
    vuelto = max(0, float(total_pagado) - float(sale.total))

    # Renderizar plantilla
    html = render_template(
        'sales/imprimir.html',
        factura=sale,
        empresa=empresa,
        iva_10=iva_10,
        iva_5=iva_5,
        iva_exento=iva_exento,
        cliente=cliente,
        total_pagado=total_pagado,
        vuelto=vuelto,
        movimientos=movimientos
    )

    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    # Opciones recomendadas para evitar errores de protocolo/recursos locales
    options = {
        '--enable-local-file-access': None,
        '--no-stop-slow-scripts': None,
        '--disable-smart-shrinking': None,
        '--quiet': None,
    }
    try:
        pdf = pdfkit.from_string(html, False, options=options, configuration=config)
    except IOError as e:
        # Re-raise con más contexto para facilitar debugging
        raise IOError(f"wkhtmltopdf failed when rendering invoice {sale.id}: {e}") from e

    response = make_response(pdf)
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'inline; filename=factura_{sale.document_number}.pdf'
    return response
@main_bp.route('/api/next-invoice-number')
def api_next_invoice_number():
    empresa = Empresa.query.first()
    if not empresa:
        return jsonify({'invoice_number': '001-001-0000001'})  # fallback

    last_sale = Sale.query.order_by(Sale.id.desc()).first()

    if last_sale and last_sale.document_number.isdigit():
        try:
            last_num = int(last_sale.document_number)
            next_num = last_num + 1
        except:
            next_num = 1
    else:
        next_num = 1

    next_invoice = f"{empresa.establecimiento}-{empresa.punto_expedicion}-{next_num:07d}"

    return jsonify({'invoice_number': next_invoice})

@main_bp.route('/api/clientes')
def buscar_cliente_aproximado():
    search = request.args.get('search')
    ruc = request.args.get('ruc')
    results = []
    if search:
        # Búsqueda aproximada por RUC o nombre
        query = Customer.query.filter(
            (Customer.ruc.ilike(f"%{search}%")) | (Customer.name.ilike(f"%{search}%"))
        ).all()
        for cliente in query:
            results.append({'id': cliente.id, 'name': cliente.name, 'ruc': cliente.ruc})
        return jsonify(results)
    elif ruc:
        cliente = Customer.query.filter_by(ruc=ruc).first()
        if cliente:
            return jsonify({'id': cliente.id, 'name': cliente.name, 'ruc': cliente.ruc})
        else:
            return jsonify({'error': 'Cliente no encontrado'}), 404
    else:
        return jsonify({'error': 'Parámetro de búsqueda no proporcionado'}), 400

# Purchases
@main_bp.route('/purchases')
@login_required
def purchases_list():
    page = request.args.get('page', 1, type=int)
    purchases = Purchase.query.order_by(Purchase.purchase_date.desc()).paginate(page=page, per_page=20, error_out=False)
    return render_template('purchases/list.html', purchases=purchases)

@main_bp.route('/purchases/new', methods=['GET', 'POST'])
@login_required
def purchases_new():
    print('[DEBUG] Ingresando a purchases_new')
    # Buscar la caja abierta del usuario actual
    cash_session = CashSession.query.filter_by(user_id=current_user.id, status='open').order_by(CashSession.opening_time.desc()).first()
    print('[DEBUG] Caja abierta encontrada para movimiento:', cash_session)
    # Si no hay caja abierta, no permitir crear compras (redirigir a apertura)
    if not cash_session:
        flash('No tienes una caja abierta. Abre la caja antes de registrar una compra.', 'warning')
        return redirect(url_for('box.open_cash'))
    if request.method == 'POST':
        if not request.is_json:
            return jsonify({'error': 'La solicitud debe ser JSON'}), 400
        try:
            print('[DEBUG] Datos recibidos:', request.get_json())
            data = request.get_json()
            print('[DEBUG] Creando Purchase')
            purchase = Purchase(
                invoice_number=data.get('invoice_number'),
                supplier_id=data.get('supplier_id'),
                user_id=current_user.id,
                notes=data.get('notes', '')
            )
            db.session.add(purchase)
            db.session.flush()  # Necesario para obtener purchase.id
            print('[DEBUG] Purchase creado con ID:', purchase.id)

            subtotal = Decimal('0')
            iva_5 = Decimal('0')
            iva_10 = Decimal('0')

            for item in data.get('items', []):
                print('[DEBUG] Procesando item:', item)
                product = Product.query.get(item['product_id'])
                print('[DEBUG] Producto encontrado:', product)
                if not product:
                    db.session.rollback()
                    return jsonify({'error': 'Producto no encontrado'}), 400

                quantity = int(item['quantity'])
                unit_price = Decimal(str(item['unit_price']))
                item_subtotal = quantity * unit_price

                print('[DEBUG] Creando PurchaseDetail para producto:', product.id)
                detail = PurchaseDetail(
                    purchase_id=purchase.id,
                    product_id=product.id,
                    quantity=quantity,
                    unit_price=unit_price,
                    subtotal=item_subtotal,
                    iva_type=product.iva_type
                )
                db.session.add(detail)

                # ✅ Actualiza el producto
                product.stock_current += quantity
                product.cost_price = unit_price
                print('[DEBUG] Stock y costo actualizados para producto:', product.id)

                subtotal += item_subtotal
                if product.iva_type == '5':
                    iva_5 += calculate_iva(item_subtotal, '5')
                elif product.iva_type == '10':
                    iva_10 += calculate_iva(item_subtotal, '10')

            purchase.subtotal = subtotal
            purchase.iva_5 = iva_5
            purchase.iva_10 = iva_10
            purchase.total = subtotal  # El total es igual al subtotal porque el precio ya incluye IVA
            print('[DEBUG] Totales de la compra:', subtotal, iva_5, iva_10)

            # Solo guardar movimiento de caja si pay_with_cash es True
            pay_with_cash = data.get('pay_with_cash', True)
            print('[DEBUG] Valor de pay_with_cash:', pay_with_cash)
            if pay_with_cash:
                print('[DEBUG] Creando CashMovement para la compra')
                cash_movement = CashMovement(
                    type='egreso',
                    amount=purchase.total,
                    description=f'Compra - Factura {purchase.invoice_number}',
                    reference_type='purchase',
                    reference_id=purchase.id,
                    user_id=current_user.id,
                    cash_session_id=cash_session.id if cash_session else None
                )
                db.session.add(cash_movement)
                print('[DEBUG] CashMovement creado con cash_session_id:', cash_movement.cash_session_id)
            else:
                print('[DEBUG] No se crea CashMovement porque pay_with_cash es False')

            db.session.commit()
            print('[DEBUG] Compra y movimientos guardados')

            return jsonify({
                'success': True,
                'purchase_id': purchase.id,
                'invoice_number': purchase.invoice_number
            })
        except Exception as err:
            print('[ERROR] Error al registrar la compra:', err)
            db.session.rollback()
            return jsonify({'error': f'Error al registrar la compra: {str(err)}'}), 500

    form = PurchaseForm()
    products = Product.query.filter_by(is_active=True).all()
    return render_template('purchases/form.html', form=form, products=products)

@main_bp.route('/api/suppliers/search')
def search_suppliers():
    query = request.args.get('q', '').lower()
    results = Supplier.query.filter(
        (Supplier.name.ilike(f'%{query}%')) |
        (Supplier.ruc.ilike(f'%{query}%'))
    ).limit(10).all()
    return jsonify([{
        'id': s.id,
        'name': s.name,
        'ruc': s.ruc
    } for s in results])

@main_bp.route('/api/products/search')
def search_products():
    query = request.args.get('q', '').lower()
    results = Product.query.filter(
        Product.code.ilike(f'%{query}%')
    ).limit(10).all()
    return jsonify([{
        'id': p.id,
        'code': p.code,
        'name': p.name,
        'cost_price': float(p.cost_price or 0),
        'iva_type': p.iva_type
    } for p in results])

# Cash Register
@main_bp.route('/cash', methods=['GET', 'POST'])
@login_required
def cash_register():
    print('[DEBUG] Entrando a cash_register')

    # use UTC date to match box routes
    today = datetime.utcnow().date()
    from decimal import Decimal
    # Buscar la caja abierta de hoy del usuario actual
    session = CashSession.query.filter(
        CashSession.user_id == current_user.id,
        CashSession.status == 'open',
        db.func.date(CashSession.opening_time) == today
    ).first()
    opening_amount = session.opening_amount if session else Decimal('0')
    print('[DEBUG] Caja abierta:', session)

    # Si no hay sesión abierta, y el usuario es cajero, redirigir a apertura para simplificar el flujo
    if not session and getattr(current_user, 'role', None) and current_user.role.name in ('cajero', 'admin'):
        flash('No tienes una caja abierta. Serás redirigido a apertura de caja.', 'info')
        return redirect(url_for('box.open_cash'))
    # Movimientos de la caja del día
    movements = CashMovement.query.filter_by(cash_session_id=session.id).order_by(CashMovement.movement_date.desc()).all() if session else []

    # Solo considerar movimientos que afectan caja chica para totales
    movimientos_caja = [m for m in movements if getattr(m, 'cash_chica', True)]
    print('[DEBUG] Movimientos encontrados:', movements)
    # Calcular ingresos y egresos
    total_ingresos = sum(m.amount or Decimal('0') for m in movimientos_caja if m.type == 'ingreso')
    total_egresos = sum(m.amount or Decimal('0') for m in movimientos_caja if m.type == 'egreso')
    balance = opening_amount + total_ingresos - total_egresos
    print('[DEBUG] Ingresos:', total_ingresos, 'Egresos:', total_egresos, 'Balance:', balance)

    # Calcular ventas_total solo con movimientos de caja tipo ingreso, referencia 'sale', sesión actual y cash_chica
    # Pero para la vista queremos mostrar únicamente el movimiento agregado por la venta
    # (payment_method == 'venta') — si no existe ese campo en registros antiguos, usar
    # como fallback la descripción que comienza con 'Venta - Factura'.
    ventas_movimientos = [
        m for m in movimientos_caja
        if m.type == 'ingreso' and m.reference_type == 'sale' and (
            (getattr(m, 'payment_method', '') == 'venta') or 
            ((getattr(m, 'description', '') or '').lower().startswith('venta - factura'))
        )
    ]
    ventas_total = sum(float(m.amount) for m in ventas_movimientos)

    # Solo sumar compras que generaron movimiento de caja (egreso, referencia purchase, sesión actual y cash_chica)
    compras_movimientos = [m for m in movimientos_caja if m.type == 'egreso' and m.reference_type == 'purchase']
    compras_total = sum(float(m.amount) for m in compras_movimientos)
    print('[DEBUG] Compras total (solo pagadas con caja):', compras_total)

    form = CashMovementForm()
    if form.validate_on_submit():
        print('[DEBUG] Valor de cash_chica recibido en formulario:', form.cash_chica.data)
        # Asociar movimiento a la caja abierta
        cash_session_id = session.id if session else None
        movement = CashMovement(
            type=form.type.data,
            amount=form.amount.data,
            description=form.description.data,
            reference_type='manual',
            user_id=current_user.id,
            movement_date=datetime.now(),
            cash_chica=form.cash_chica.data,
            cash_session_id=cash_session_id
        )
        db.session.add(movement)
        db.session.commit()
        flash('Movimiento registrado exitosamente', 'success')
        return redirect(url_for('main.cash_register'))

    # Otros ingresos: ingresos manuales (no ventas)
    manual_ingresos = sum(float(m.amount) for m in movimientos_caja if m.type == 'ingreso' and m.reference_type == 'manual')
    # Otros egresos: egresos manuales (no compras)
    manual_egresos = sum(float(m.amount) for m in movimientos_caja if m.type == 'egreso' and m.reference_type == 'manual')

    return render_template('cash/register.html',
                           movements=ventas_movimientos,
                           total_ingresos=total_ingresos,
                           total_egresos=total_egresos,
                           balance=balance,
                           ventas_total=ventas_total,
                           compras_total=compras_total,
                           manual_ingresos=manual_ingresos,
                           manual_egresos=manual_egresos,
                           opening_amount=opening_amount,
                           form=form,
                           moment=datetime.now())


# Reports
@main_bp.route('/reports')
@login_required
def reports_index():
    return render_template('reports/index.html', moment=datetime.now())

@main_bp.route('/reports/sales')
@login_required
def reports_sales():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    if not start_date:
        start_date = datetime.now().replace(day=1).strftime('%Y-%m-%d')
    if not end_date:
        end_date = datetime.now().strftime('%Y-%m-%d')
    query = Sale.query.filter_by(status='completed').filter(
        Sale.sale_date >= datetime.strptime(start_date, '%Y-%m-%d'),
        Sale.sale_date <= datetime.strptime(end_date, '%Y-%m-%d')
    )
    sales = query.all()
    total_revenue = sum(sale.total for sale in sales)
    return render_template('reports/sales.html',
                           sales=sales,
                           total_revenue=total_revenue,
                           start_date=start_date,
                           end_date=end_date)

# Admin
@main_bp.route('/admin/users')
@login_required
def admin_users():
    if not current_user.role or current_user.role.name != 'admin':
        abort(403)
    users = User.query.all()
    return render_template('admin/users.html', users=users)

@main_bp.route('/admin/users/new', methods=['GET', 'POST'])
@login_required
def admin_users_new():
    if not current_user.role or current_user.role.name != 'admin':
        abort(403)
    form = UserForm()
    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data,
            first_name=form.first_name.data,
            last_name=form.last_name.data,
            role_id=form.role_id.data,
            is_active=form.is_active.data
        )
        if form.password.data:
            user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Usuario creado exitosamente', 'success')
        return redirect(url_for('main.admin_users'))
    return render_template('admin/user_form.html', form=form, title='Nuevo Usuario')


@main_bp.route('/admin/users/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def admin_users_edit(id):
    if not current_user.role or current_user.role.name != 'admin':
        abort(403)
    user = User.query.get_or_404(id)
    form = UserForm(obj=user)
    if form.validate_on_submit():
        user.username = form.username.data
        user.email = form.email.data
        user.first_name = form.first_name.data
        user.last_name = form.last_name.data
        user.role_id = form.role_id.data
        user.is_active = form.is_active.data
        if form.password.data:
            user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Usuario actualizado exitosamente', 'success')
        return redirect(url_for('main.admin_users'))
    return render_template('admin/user_form.html', form=form, title='Editar Usuario')

# API
@main_bp.route('/api/products/<int:id>')
@login_required
def api_product_detail(id):
    product = Product.query.get_or_404(id)
    return jsonify({
        'id': product.id,
        'code': product.code,
        'name': product.name,
        'sale_price': float(product.sale_price),
        'stock_current': product.stock_current,
        'iva_type': product.iva_type
    })

@main_bp.route('/api/customers/search')
@login_required
def api_customers_search():
    q = request.args.get('q', '')
    customers = Customer.query.filter(
        Customer.name.contains(q),
        Customer.is_active == True
    ).limit(10).all()
    return jsonify([{
        'id': c.id,
        'name': c.name,
        'ruc': c.ruc
    } for c in customers])

# Template Filters
@main_bp.app_template_filter('currency')
def currency_filter(amount):
    return format_currency(amount)

# Error Handlers
@main_bp.app_errorhandler(403)
def forbidden(error):
    return render_template('403.html'), 403

@main_bp.app_errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

#---------Empresa---------------
@main_bp.route('/empresa', methods=['GET', 'POST'])
@login_required
def empresa_datos():
    if not current_user.role.name == 'admin':
        flash('Acceso denegado.', 'error')
        return redirect(url_for('main.dashboard'))

    empresa = Empresa.query.first()
    if request.method == 'POST':
        if not empresa:
            empresa = Empresa()

        empresa.nombre = request.form['nombre']
        empresa.ruc = request.form['ruc']
        empresa.direccion = request.form['direccion']
        empresa.ciudad = request.form['ciudad']
        empresa.telefono = request.form['telefono']
        empresa.timbrado_numero = request.form['timbrado_numero']
        empresa.timbrado_vigencia_desde = request.form['timbrado_vigencia_desde']
        empresa.timbrado_vigencia_hasta = request.form['timbrado_vigencia_hasta']
        empresa.establecimiento = request.form['establecimiento']
        empresa.punto_expedicion = request.form['punto_expedicion']
        empresa.moneda = request.form['moneda']

        db.session.add(empresa)
        db.session.commit()
        flash('Datos de la empresa guardados correctamente.', 'success')
        return redirect(url_for('main.empresa_datos'))

    return render_template('empresa/datos_empresa.html', empresa=empresa)

#-------------PDF y Excel----------------

@main_bp.route('/cash/export/excel')
@login_required
def export_cash_excel():
    today = datetime.now().date()
    movements = CashMovement.query.filter(
        CashMovement.movement_date >= today
    ).order_by(CashMovement.movement_date).all()

    data = [{
        'Hora': m.movement_date.strftime('%H:%M'),
        'Tipo': m.type.capitalize(),
        'Descripción': m.description,
        'Monto': float(m.amount),
        'Usuario': m.user.first_name if m.user else '---'
    } for m in movements]

    df = pd.DataFrame(data)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Movimientos')

    output.seek(0)
    filename = f"movimientos_caja_{today.strftime('%Y%m%d')}.xlsx"
    return send_file(output, as_attachment=True, download_name=filename, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@main_bp.route('/cash/export/pdf')
@login_required
def export_cash_pdf():
    today = datetime.now().date()
    movements = CashMovement.query.filter(
        CashMovement.movement_date >= today
    ).order_by(CashMovement.movement_date).all()

    total_ingresos = sum(m.amount for m in movements if m.type == 'ingreso')
    total_egresos = sum(m.amount for m in movements if m.type == 'egreso')
    balance = total_ingresos - total_egresos

    html = render_template('cash/pdf_report.html',
                           movements=movements,
                           total_ingresos=total_ingresos,
                           total_egresos=total_egresos,
                           balance=balance,
                           moment=datetime.now())

    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    filename = f"reporte_caja_{today.strftime('%Y%m%d')}.pdf"
    return send_file(BytesIO(pdf), download_name=filename, as_attachment=True, mimetype='application/pdf')

#-------------Reports PDF----------------
# --- RUTA: Ventas por período ---
@main_bp.route('/reports/sales/periodo', methods=['GET'])
@login_required
def reports_sales_period():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    if not start_date or not end_date:
        return redirect(url_for('main.reports_index'))

    start = datetime.strptime(start_date, '%Y-%m-%d')
    end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)

    sales = Sale.query.filter(Sale.sale_date >= start, Sale.sale_date < end).all()

    # Calcular totales generales
    total_general = sum(s.total or 0 for s in sales)
    total_iva_5 = sum(s.iva_5 or 0 for s in sales)
    total_iva_10 = sum(s.iva_10 or 0 for s in sales)
    subtotal_general = sum(s.subtotal or 0 for s in sales)
    total_exento = 0

    # Procesar ventas individuales con exento calculado por venta
    ventas = []
    for s in sales:
        exento = float(s.total or 0) - float(s.subtotal or 0) - float(s.iva_10 or 0) - float(s.iva_5 or 0)
        exento = max(exento, 0)
        total_exento += exento
        ventas.append({
            'venta': s,
            'exento': exento
        })

    totales = {
        'total': total_general,
        'iva_5': total_iva_5,
        'iva_10': total_iva_10,
        'subtotal': subtotal_general,
        'exento': total_exento
    }

    html = render_template(
        'reports/pdf/ventas_periodo.html',
        sales=ventas,
        start=start,
        end=end,
        totales=totales,
        fecha_generacion=datetime.now(),
        user=current_user
    )
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='ventas_periodo.pdf')

# --- RUTA: Productos más vendidos ---
@main_bp.route('/reports/sales/top-products', methods=['GET'])
@login_required
def reports_sales_top_products():
    today = datetime.today()
    start = today.replace(day=1)
    end = today + timedelta(days=1)

    top_products = (
        db.session.query(
            Product.code,
            Product.name,
            func.sum(SaleDetail.quantity).label('total_qty'),
            func.sum(SaleDetail.quantity * SaleDetail.unit_price).label('total_amount')
        )
        .join(SaleDetail.product)
        .join(SaleDetail.sale)
        .filter(Sale.sale_date >= start, Sale.sale_date < end)
        .group_by(Product.id)
        .order_by(func.sum(SaleDetail.quantity).desc())
        .limit(10)
        .all()
    )

    html = render_template(
        'reports/pdf/productos_mas_vendidos.html',
        productos=top_products,
        start=start,
        end=end,
        fecha_generacion=datetime.now(),
        user=current_user
    )
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='productos_mas_vendidos.pdf')

# --- RUTA: Ventas por Cliente ---
@main_bp.route('/reports/sales/by-client', methods=['GET'])
@login_required
def reports_sales_by_client():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    cliente = request.args.get('cliente')
    detalle = request.args.get('detalle') == 'si'

    if not start_date or not end_date:
        return redirect(url_for('main.reports'))

    start = datetime.strptime(start_date, '%Y-%m-%d')
    end = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)

    query = Sale.query.filter(Sale.date >= start, Sale.date < end)

    if cliente:
        query = query.join(Sale.customer).filter(
            (Customer.name.ilike(f"%{cliente}%")) | (Customer.ruc.ilike(f"%{cliente}%"))
        )

    sales = query.all()

    html = render_template('reportes/ventas_cliente_pdf.html', sales=sales, start=start, end=end, detalle=detalle, user=current_user)
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='ventas_cliente.pdf')

# --- Stock Bajo: Productos con stock_current <= stock_min ---
@main_bp.route('/reports/inventory/low-stock', methods=['GET'])
@login_required
def reports_inventory_low_stock():
    productos_bajo_stock = Product.query.filter(Product.stock_current <= Product.stock_min).order_by(Product.stock_current.asc()).all()
    html = render_template(
        'reports/pdf/low_stock_pdf.html',
        productos=productos_bajo_stock,
        fecha_generacion=datetime.now(),
        user=current_user
    )
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='stock_bajo.pdf')

# --- Inventario por Categoría: Listado de productos por categoría ---
@main_bp.route('/reports/inventory/by-category', methods=['GET'])
@login_required
def reports_inventory_by_category():
    categorias = Category.query.filter(Category.is_active==True).order_by(Category.name).all()
    html = render_template(
        'reports/pdf/inventory_by_category_pdf.html',
        categorias=categorias,
        fecha_generacion=datetime.now(),
        user=current_user
    )
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='inventario_por_categoria.pdf')

# --- Valorización de Stock: Valor total del inventario actual ---
@main_bp.route('/reports/inventory/stock-valuation', methods=['GET'])
@login_required
def reports_inventory_stock_valuation():
    # Calcular el valor total: sum(stock_current * sale_price) para todos los productos activos
    total_valor = db.session.query(
        func.sum(Product.stock_current * Product.sale_price)
    ).filter(Product.is_active==True).scalar() or 0

    productos = Product.query.filter(Product.is_active==True).order_by(Product.name).all()

    html = render_template(
        'reports/pdf/stock_valuation_pdf.html',
        productos=productos,
        total_valor=total_valor,
        fecha_generacion=datetime.now(),
        user=current_user
    )
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='valorizacion_stock.pdf')

# Mostrar página principal de reportes financieros
@main_bp.route('/reports/financial')
@login_required
def reports_financial():
    return render_template('reports/financial.html')

# --- Flujo de caja PDF ---
@main_bp.route('/reports/financial/cash_flow', methods=['POST'])
@login_required
def reports_financial_cash_flow():
    # Leer fechas del formulario
    fecha_desde = request.form.get('fecha_desde')
    fecha_hasta = request.form.get('fecha_hasta')
    try:
        dt_desde = datetime.strptime(fecha_desde, '%Y-%m-%d')
        dt_hasta = datetime.strptime(fecha_hasta, '%Y-%m-%d')
    except:
        return "Formato de fecha inválido", 400

    # Consultar ingresos y egresos en el rango
    ingresos = db.session.query(func.coalesce(func.sum(CashMovement.amount), 0))\
        .filter(CashMovement.type == 'ingreso')\
        .filter(and_(CashMovement.movement_date >= dt_desde, CashMovement.movement_date <= dt_hasta)).scalar()

    egresos = db.session.query(func.coalesce(func.sum(CashMovement.amount), 0))\
        .filter(CashMovement.type == 'egreso')\
        .filter(and_(CashMovement.movement_date >= dt_desde, CashMovement.movement_date <= dt_hasta)).scalar()

    balance = ingresos - egresos

    # Generar PDF con plantilla (usar tu método preferido)
    rendered = render_template('reports/pdf/cash_flow_pdf.html', ingresos=ingresos, egresos=egresos, balance=balance,
                               fecha_desde=dt_desde, fecha_hasta=dt_hasta)

    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(rendered, False, configuration=config)

    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='flujo_de_caja.pdf')


# --- Rentabilidad PDF ---
@main_bp.route('/reports/financial/profitability', methods=['POST'])
@login_required
def reports_financial_profitability():
    fecha_desde = request.form.get('fecha_desde')
    fecha_hasta = request.form.get('fecha_hasta')
    try:
        dt_desde = datetime.strptime(fecha_desde, '%Y-%m-%d')
        dt_hasta = datetime.strptime(fecha_hasta, '%Y-%m-%d')
    except:
        return "Formato de fecha inválido", 400

    # Ejemplo básico: sumar ventas y compras para calcular margen bruto (simplificado)
    ventas = db.session.query(func.coalesce(func.sum(Sale.total), 0))\
        .filter(and_(Sale.sale_date >= dt_desde, Sale.sale_date <= dt_hasta)).scalar()

    compras = db.session.query(func.coalesce(func.sum(Purchase.total), 0))\
        .filter(and_(Purchase.purchase_date >= dt_desde, Purchase.purchase_date <= dt_hasta)).scalar()

    margen_bruto = ventas - compras
    margen_porcentaje = (margen_bruto / ventas * 100) if ventas > 0 else 0

    rendered = render_template('reports/pdf/profitability_pdf.html', ventas=ventas, compras=compras,
                               margen_bruto=margen_bruto, margen_porcentaje=margen_porcentaje,
                               fecha_desde=dt_desde, fecha_hasta=dt_hasta)
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(rendered, False, configuration=config)

    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='rentabilidad.pdf')


# --- Compras por Proveedor PDF ---
@main_bp.route('/reports/financial/purchases_by_supplier', methods=['POST'])
@login_required
def reports_financial_purchases_by_supplier():
    supplier_id = request.form.get('supplier_id')
    include_all = request.form.get('include_all') == 'true'

    # Si include_all, traemos todas las compras con sus proveedores
    if include_all:
        compras = db.session.query(Purchase, Supplier).join(Supplier).all()
        # compras es lista de tuplas (Purchase, Supplier)
        # Vamos a agrupar o pasar directo a plantilla
        rendered = render_template('reports/pdf/purchases_by_supplier_pdf.html',
                                   compras=compras, supplier=None, include_all=True)
    else:
        # Por proveedor específico
        if not supplier_id:
            return "Proveedor no especificado", 400
        supplier = Supplier.query.get(supplier_id)
        if not supplier:
            return "Proveedor no encontrado", 404

        compras = Purchase.query.filter(Purchase.supplier_id == supplier_id).all()

        rendered = render_template('reports/pdf/purchases_by_supplier_pdf.html',
                                   compras=compras, supplier=supplier, include_all=False)

    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(rendered, False, configuration=config)

    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='compras_por_proveedor.pdf')

#----------orders-----------------
@main_bp.route('/orders/new', methods=['GET'])
@login_required
@role_required('vendedor')
def orders_new():
    # Obtener productos activos
    products = Product.query.filter_by(is_active=True).all()
    product_list = [{
        'id': p.id,
        'code': p.code,
        'name': p.name,
        'sale_price': float(p.sale_price),
        'stock_current': p.stock_current,
        'iva_type': p.iva_type
    } for p in products]
    return render_template('orders/form.html', products=products, product_list=product_list)

@main_bp.route('/orders/new', methods=['POST'])
@login_required
@role_required('vendedor')
def create_order():
    data = request.get_json()

    items = data.get('items')
    customer_id = data.get('customer_id')
    cliente_ocasional = data.get('clienteOcasional')
    if not items or len(items) == 0:
        return jsonify({'success': False, 'error': 'No hay productos en el pedido.'}), 400
    if not customer_id and not cliente_ocasional:
        return jsonify({'success': False, 'error': 'Cliente requerido.'}), 400

    # Si es cliente ocasional, buscar o crear el cliente ocasional
    if cliente_ocasional:
        from app.models import Customer
        # Usar RUC numérico válido para RG90
        ruc_ocacional = '44444401'
        ocasional = Customer.query.filter_by(ruc=ruc_ocacional).first()
        if not ocasional:
            ocasional = Customer(name='Cliente Ocasional', ruc=ruc_ocacional)
            db.session.add(ocasional)
            db.session.commit()
        customer_id = ocasional.id

    # Crear el pedido en la tabla Order
    order = Order(
        customer_id=customer_id,
        seller_id=current_user.id,
        status='pending',
        created_at=datetime.utcnow()
    )
    db.session.add(order)
    db.session.flush()  # Para obtener order.id

    # Agregar detalles
    for i in items:
        product = Product.query.get(i['product_id'])
        if not product:
            db.session.rollback()
            return jsonify({'success': False, 'error': f'Producto ID {i["product_id"]} no encontrado.'}), 404
        quantity = i.get('quantity', 0)
        unit_price = i.get('unit_price', 0)
        subtotal = quantity * unit_price
        detail = OrderDetail(
            order_id=order.id,
            product_id=product.id,
            quantity=quantity,
            unit_price=unit_price,
            subtotal=subtotal
        )
        db.session.add(detail)

    db.session.commit()
    return jsonify({'success': True, 'order_id': order.id})



@main_bp.route('/orders/<int:order_id>/pay', methods=['POST'])
@login_required
@role_required('cajero')
def pay_order(order_id):
    data = request.get_json()
    sale = Sale.query.get_or_404(order_id)

    # Verificar que exista una caja abierta para el usuario antes de cobrar
    cash_session = CashSession.query.filter_by(user_id=current_user.id, status='open').order_by(CashSession.opening_time.desc()).first()
    if not cash_session:
        return jsonify({'success': False, 'error': 'No hay caja abierta. Abra la caja antes de cobrar.'}), 400

    if sale.status != 'pending':
        return jsonify({'success': False, 'error': 'El pedido ya fue cobrado o no está pendiente.'}), 400

    # Validar pagos
    payments = data.get('payment_breakdown', {})
    efectivo = float(payments.get('efectivo', 0))
    tarjeta = float(payments.get('tarjeta', 0))
    total_pagado = efectivo + tarjeta

    # Calcular totales de la venta
    total_venta = sale.total or 0
    if total_pagado < total_venta:
        return jsonify({'success': False, 'error': 'El pago total no cubre el monto de la venta.'}), 400

    # Actualizar estado a completado
    sale.status = 'completed'
    sale.sale_date = datetime.now()

    # Guardar movimientos de caja si es efectivo o tarjeta (ejemplo simple)
    if efectivo > 0:
        ingreso_efectivo = CashMovement(
            movement_date=datetime.now(),
            type='ingreso',
            description=f'Pago efectivo - Venta {sale.id}',
            amount=efectivo,
            user_id=current_user.id,
            reference_type='sale',
            reference_id=sale.id
        )
        db.session.add(ingreso_efectivo)
    if tarjeta > 0:
        ingreso_tarjeta = CashMovement(
            movement_date=datetime.now(),
            type='ingreso',
            description=f'Pago tarjeta - Venta {sale.id}',
            amount=tarjeta,
            user_id=current_user.id,
            reference_type='sale',
            reference_id=sale.id
        )
        db.session.add(ingreso_tarjeta)
    db.session.commit()

    # Calcular vuelto REAL desde movimientos de caja (igual que imprimir.html)
    # Excluir el movimiento agregado por la venta (payment_method='venta') para
    # evitar doble conteo cuando también existen movimientos por método.
    all_movimientos = CashMovement.query.filter_by(reference_type='sale', reference_id=sale.id).all()
    payment_movimientos = [m for m in all_movimientos if getattr(m, 'payment_method', '') != 'venta' and getattr(m, 'type', '') == 'ingreso']
    if payment_movimientos:
        movimientos = payment_movimientos
    else:
        movimientos = [m for m in all_movimientos if getattr(m, 'type', '') == 'ingreso']
    total_pagado = sum([float(m.amount) for m in movimientos])
    vuelto = max(0, total_pagado - float(sale.total))

    return jsonify({'success': True, 'sale_id': sale.id, 'invoice_number': sale.invoice_number or '', 'vuelto': vuelto})

@main_bp.route('/orders/pending')
@login_required
@role_required('cajero')
def orders_pending():
    # Listar pedidos pendientes para el cajero, ordenados por fecha descendente
    pending_orders = Order.query.filter_by(status='pending').order_by(Order.created_at.desc()).all()
    return render_template('orders/pending.html', orders=pending_orders)

@main_bp.route('/orders/<int:order_id>/detail')
@login_required
@role_required('cajero')
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template('orders/detail.html', order=order)

@main_bp.route('/orders/<int:order_id>/delete', methods=['POST'])
@login_required
@role_required('cajero')
def order_delete(order_id):
    order = Order.query.get_or_404(order_id)
    db.session.delete(order)
    db.session.commit()
    flash('Pedido eliminado correctamente.', 'success')
    return redirect(url_for('main.orders_pending'))

@main_bp.route('/orders/<int:order_id>/charge', methods=['GET'])
@login_required
@role_required('cajero')
def order_charge(order_id):
    order = Order.query.get_or_404(order_id)
    # Verificar que exista una caja abierta para el usuario antes de permitir cobrar
    cash_session = CashSession.query.filter_by(user_id=current_user.id, status='open').order_by(CashSession.opening_time.desc()).first()
    if not cash_session:
        flash('No tienes una caja abierta. Por favor realiza la apertura de caja antes de cobrar pedidos.', 'warning')
        return redirect(url_for('box.open_cash'))
    customer = order.customer
    # Preparar datos del cliente
    prefill_customer = {
        'id': customer.id,
        'name': customer.name,
        'ruc': customer.ruc
    } if customer else None
    # Preparar productos del pedido
    prefill_items = []
    for detail in order.details:
        product = detail.product
        prefill_items.append({
            'product_id': product.id,
            'code': product.code,
            'name': product.name,
            'quantity': detail.quantity,
            'unit_price': float(detail.unit_price),
            'iva_type': product.iva_type
        })
    # Obtener productos activos para el formulario de ventas
    products = Product.query.filter_by(is_active=True).all()
    product_list = [{
        'id': p.id,
        'code': p.code,
        'name': p.name,
        'sale_price': float(p.sale_price),
        'stock_current': p.stock_current,
        'iva_type': p.iva_type
    } for p in products]
    empresa = Empresa.query.first()
    return render_template(
        'sales/form.html',
        empresa=empresa,
        products=products,
        product_list=product_list,
        prefill_items=prefill_items,
        prefill_customer=prefill_customer,
        order_id=order_id  # <-- Asegura que order_id esté en el contexto
    )

@main_bp.route('/test')
def test():
    return "Ruta test OK"

# Ruta temporal para actualizar el RUC del cliente ocasional
@main_bp.route('/admin/fix_ruc_ocasional')
@login_required
def fix_ruc_ocasional():
    if not current_user.role or current_user.role.name != 'admin':
        return "Acceso denegado", 403
    from app.models import Customer
    count = Customer.query.filter_by(ruc='OCASIONAL').update({Customer.ruc: '44444401'})
    db.session.commit()
    return f"Clientes actualizados: {count}", 200

@main_bp.route('/rg90/ventas', methods=['POST'])
@login_required
def rg90_ventas():
    try:
        periodo = request.form.get('periodo')
        if not periodo or not periodo.isdigit() or len(periodo) != 6:
            return jsonify({'ok': False, 'errores': ['Período inválido']}), 400
        archivo = generar_archivo_rg90_ventas(periodo)
        if not archivo:
            return jsonify({'ok': False, 'errores': ['No se pudo generar el archivo']}), 500
        return jsonify({'ok': True, 'archivo': archivo})
    except Exception as err:
        return jsonify({'ok': False, 'errores': [f'Error interno: {str(err)}']}), 500

@main_bp.route('/rg90/compras', methods=['POST'])
@login_required
def rg90_compras():
    try:
        periodo = request.form.get('periodo')
        if not periodo or not periodo.isdigit() or len(periodo) != 6:
            return jsonify({'ok': False, 'errores': ['Período inválido']}), 400
        archivo = generar_archivo_rg90_compras(periodo)
        if not archivo:
            return jsonify({'ok': False, 'errores': ['No se pudo generar el archivo']}), 500
        return jsonify({'ok': True, 'archivo': archivo})
    except Exception as err:
        return jsonify({'ok': False, 'errores': [f'Error interno: {str(err)}']}), 500

@main_bp.route('/rg90/download/<filename>')
@login_required
def rg90_download(filename):
    import os
    from flask import current_app
    carpeta = os.path.join(current_app.root_path, 'static', 'rg90')
    return send_from_directory(carpeta, filename, as_attachment=True)

# --- Reporte de Arqueo de Caja ---
@main_bp.route('/reports/arqueo_caja', methods=['GET'])
@login_required
def reports_arqueo_caja():
    if not (current_user.role and current_user.role.name == 'admin'):
        abort(403)
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    arqueos = []
    if fecha_desde and fecha_hasta:
        try:
            dt_desde = datetime.strptime(fecha_desde, '%Y-%m-%d')
            dt_hasta = datetime.strptime(fecha_hasta, '%Y-%m-%d') + timedelta(days=1)
            arqueos = CashSession.query.filter(
                CashSession.closing_time >= dt_desde,
                CashSession.closing_time < dt_hasta
            ).order_by(CashSession.closing_time.desc()).all()
        except Exception as e:
            flash('Fechas inválidas o error en la consulta', 'danger')
    return render_template('reports/arqueo_resultados.html', arqueos=arqueos, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta)

@main_bp.route('/reports/arqueo_caja/pdf', methods=['GET'])
@login_required
def exportar_arqueo_caja_pdf():
    if not (current_user.role and current_user.role.name == 'admin'):
        abort(403)
    fecha_desde = request.args.get('fecha_desde')
    fecha_hasta = request.args.get('fecha_hasta')
    arqueos = []
    if fecha_desde and fecha_hasta:
        try:
            dt_desde = datetime.strptime(fecha_desde, '%Y-%m-%d')
            dt_hasta = datetime.strptime(fecha_hasta, '%Y-%m-%d') + timedelta(days=1)
            arqueos = CashSession.query.filter(
                CashSession.closing_time >= dt_desde,
                CashSession.closing_time < dt_hasta
            ).order_by(CashSession.closing_time.desc()).all()
        except Exception as e:
            arqueos = []
    html = render_template('reports/arqueo_resultados.html', arqueos=arqueos, fecha_desde=fecha_desde, fecha_hasta=fecha_hasta, pdf=True, now=datetime.now)
    config = pdfkit.configuration(wkhtmltopdf=WKHTMLTOPDF_PATH)
    pdf = pdfkit.from_string(html, False, configuration=config)
    return send_file(BytesIO(pdf), mimetype='application/pdf', download_name='reporte_arqueo_caja.pdf')