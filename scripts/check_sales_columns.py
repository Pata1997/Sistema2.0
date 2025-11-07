from app import create_app, db

app = create_app()

with app.app_context():
    try:
        res = db.session.execute("SELECT column_name FROM information_schema.columns WHERE table_name='sales'")
        cols = [r[0] for r in res.fetchall()]
        print('sales table columns:', cols)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print('ERROR:', e)
