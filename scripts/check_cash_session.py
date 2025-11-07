from app import create_app, db
from app.models import CashSession, CashMovement
from datetime import datetime

app = create_app()

with app.app_context():
    today = datetime.now().date()
    sessions = CashSession.query.filter(db.func.date(CashSession.opening_time) == today).order_by(CashSession.opening_time).all()
    print('Sesiones abiertas hoy:')
    for s in sessions:
        print(f'  id={s.id} user_id={s.user_id} opening_amount={s.opening_amount} status={s.status} opening_time={s.opening_time}')
    if not sessions:
        print('No hay sesiones hoy')
    else:
        # choose last session
        s = sessions[-1]
        print('\nUsando sesión id=', s.id)
        movements = CashMovement.query.filter_by(cash_session_id=s.id).order_by(CashMovement.movement_date.desc()).all()
        print(f'Total movimientos (todos): {len(movements)}')
        for m in movements:
            print(f'  id={m.id} date={m.movement_date} type={m.type} amount={float(m.amount)} payment_method={getattr(m, "payment_method", None)} description={m.description} cash_chica={getattr(m, "cash_chica", None)} ref={m.reference_type}/{m.reference_id} cash_session_id={m.cash_session_id}')

        movimientos_caja = [m for m in movements if getattr(m, 'cash_chica', True)]
        total_ingresos = sum(float(m.amount) for m in movimientos_caja if m.type == 'ingreso')
        total_egresos = sum(float(m.amount) for m in movimientos_caja if m.type == 'egreso')
        balance = float(s.opening_amount or 0) + total_ingresos - total_egresos
        print('\nMovimientos considerados en caja (cash_chica=True):', len(movimientos_caja))
        print(' total_ingresos =', total_ingresos)
        print(' total_egresos  =', total_egresos)
        print(' opening_amount =', float(s.opening_amount or 0))
        print(' balance        =', balance)

        ventas_mov = [m for m in movimientos_caja if m.type == 'ingreso' and m.reference_type == 'sale']
        compras_mov = [m for m in movimientos_caja if m.type == 'egreso' and m.reference_type == 'purchase']
        manual_ing = [m for m in movimientos_caja if m.type == 'ingreso' and m.reference_type == 'manual']
        manual_eg = [m for m in movimientos_caja if m.type == 'egreso' and m.reference_type == 'manual']
        print('\nResumen por tipo:')
        print(' Ventas:', sum(float(m.amount) for m in ventas_mov))
        print(' Compras:', sum(float(m.amount) for m in compras_mov))
        print(' Otros ingresos:', sum(float(m.amount) for m in manual_ing))
        print(' Otros egresos:', sum(float(m.amount) for m in manual_eg))
