from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, send_file, abort
from flask_login import login_required, current_user
from app import db
from app.models import CashSession, CashMovement, CashCount
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

box_bp = Blueprint('box', __name__, url_prefix='/cash')

# 1. Apertura de caja
@box_bp.route('/open', methods=['GET', 'POST'])
@login_required
def open_cash():
    print(f"[DEBUG] open_cash: current_user.id={current_user.id}")
    session = CashSession.query.filter_by(user_id=current_user.id, status='open').first()
    print(f"[DEBUG] open_cash: caja abierta encontrada={session}")
    if session:
        flash('Ya tienes una caja abierta.', 'warning')
        print("[DEBUG] open_cash: Ya tiene caja abierta, redirigiendo a status")
        return redirect(url_for('box.cash_status'))
    if request.method == 'POST':
        opening_amount = request.form.get('opening_amount', type=float)
        print(f"[DEBUG] open_cash: monto apertura recibido={opening_amount}")
        new_session = CashSession(
            user_id=current_user.id,
            opening_amount=opening_amount,
            opening_time=datetime.utcnow(),
            status='open'
        )
        db.session.add(new_session)
        db.session.commit()
        flash('Caja abierta correctamente.', 'success')
        print(f"[DEBUG] open_cash: caja creada id={new_session.id}")
        return redirect(url_for('box.cash_status'))
    print("[DEBUG] open_cash: mostrando formulario de apertura")
    return render_template('cash/apertura.html')

# 2. Estado y movimientos de caja
@box_bp.route('/status')
@login_required
def cash_status():
    from decimal import Decimal
    from datetime import datetime
    today = datetime.utcnow().date()
    print(f"[DEBUG cash_status] Usuario: {current_user.id}, Fecha: {today}")
    session = CashSession.query.filter(
        CashSession.user_id == current_user.id,
        CashSession.status == 'open',
        db.func.date(CashSession.opening_time) == today
    ).first()
    print(f"[DEBUG cash_status] Sesión encontrada: {session}")
    movements = CashMovement.query.filter_by(cash_session_id=session.id).all() if session else []
    print(f"[DEBUG cash_status] Movimientos encontrados: {len(movements) if movements else 0}")
    if session:
        opening = session.opening_amount or Decimal('0')
        ingresos = sum(m.amount or Decimal('0') for m in movements if m.type == 'ingreso')
        egresos = sum(m.amount or Decimal('0') for m in movements if m.type == 'egreso')
        balance = opening + ingresos - egresos
        print(f"[DEBUG cash_status] opening={opening}, ingresos={ingresos}, egresos={egresos}, balance={balance}")
    else:
        ingresos = egresos = balance = 0
        print("[DEBUG cash_status] No hay sesión de caja para hoy.")
    return render_template('cash/status.html', session=session, movements=movements, ingresos=ingresos, egresos=egresos, balance=balance)

@box_bp.route('/movement', methods=['POST'])
@login_required
def add_movement():
    session = CashSession.query.filter_by(user_id=current_user.id, status='open').first()
    if not session:
        return jsonify({'error': 'No hay caja abierta.'}), 400
    amount = request.form.get('amount', type=float)
    movement_type = request.form.get('type')
    payment_method = request.form.get('payment_method')
    description = request.form.get('description')
    cash_chica = request.form.get('cash_chica') == 'on'
    movement = CashMovement(
        cash_session_id=session.id,
        type=movement_type,
        amount=amount,
        payment_method=payment_method,
        description=description,
        user_id=current_user.id,
        movement_date=datetime.utcnow(),
        reference_type='gasto' if movement_type == 'egreso' else 'venta',
        reference_id=None
    )
    db.session.add(movement)
    db.session.commit()
    flash('Movimiento registrado.', 'success')
    return redirect(url_for('box.cash_status'))

# 3. Cierre y arqueo de caja
@box_bp.route('/close', methods=['GET', 'POST'])
@login_required
def close_cash():
    # Try to get explicit session_id from args (GET) or form (POST)
    session_id = request.args.get('session_id', type=int) if request.method == 'GET' else request.form.get('session_id', type=int)
    session = None
    if session_id:
        session = CashSession.query.get(session_id)
        logger.debug("close_cash: session_id param provided=%s -> session=%s", session_id, session)
    # Fallback to the user's open session (existing behavior)
    if not session:
        session = CashSession.query.filter_by(user_id=current_user.id, status='open').first()
        logger.debug("close_cash: fallback query for user %s -> session=%s", current_user.id, session)

    if not session:
        flash('No hay caja abierta.', 'warning')
        return redirect(url_for('box.cash_status'))

    # Ensure that only the owner or admin can close the session
    if session.user_id != current_user.id and (not current_user.role or current_user.role.name != 'admin'):
        logger.warning("close_cash: user %s attempted to close session %s owned by %s", current_user.id, session.id, session.user_id)
        abort(403)

    if request.method == 'POST':
        total_caja = request.form.get('total_caja', type=float)
        # Calcular expected_amount considerando solo los movimientos que afectan
        # la caja chica (campo `cash_chica=True`). Esto evita doble conteo de
        # movimientos auxiliares (desglose de pagos) que no representan
        # efectivo físico.
        ingresos_caja = sum(m.amount for m in session.movements if m.type == 'ingreso' and getattr(m, 'cash_chica', True))
        egresos_caja = sum(m.amount for m in session.movements if m.type == 'egreso' and getattr(m, 'cash_chica', True))
        expected_amount = session.opening_amount + ingresos_caja - egresos_caja
        session.closing_time = datetime.utcnow()
        session.closing_amount = total_caja
        session.expected_amount = expected_amount
        from decimal import Decimal
        session.difference = Decimal(str(total_caja)) - expected_amount
        session.status = 'closed'
        db.session.commit()
        logger.info("close_cash: session %s closed by user %s; closing_amount=%s expected=%s", session.id, current_user.id, total_caja, expected_amount)
        # Renderizar una página que descarga el PDF y luego redirige a apertura
        return render_template('cash/descarga_pdf_y_apertura.html', session_id=session.id)
    return render_template('cash/cierre.html', session=session)
# Ruta para descargar el PDF de cierre de caja
from app.pdf_utils import generar_pdf_cierre_caja

@box_bp.route('/pdf/<int:session_id>')
@login_required
def cash_pdf(session_id):
    pdf_buffer = generar_pdf_cierre_caja(session_id)
    return send_file(pdf_buffer, as_attachment=True, download_name=f"cierre_caja_{session_id}.pdf", mimetype='application/pdf')

# 4. Historial de sesiones y arqueos
@box_bp.route('/history')
@login_required
def cash_history():
    sessions = CashSession.query.filter_by(user_id=current_user.id).order_by(CashSession.opening_time.desc()).all()
    return render_template('cash/historial.html', sessions=sessions)
