# crear_usuario.py

from app import db, create_app
from app.models import User, Role

app = create_app()

with app.app_context():
    # Crear roles si no existen
    rol_admin = Role.query.filter_by(name='admin').first()
    if not rol_admin:
        rol_admin = Role(name='admin', description='Administrador del sistema')
        db.session.add(rol_admin)
        db.session.commit()
        print("Rol 'admin' creado.")

    # Crear rol vendedor si no existe
    rol_vendedor = Role.query.filter_by(name='vendedor').first()
    if not rol_vendedor:
        rol_vendedor = Role(name='vendedor', description='Vendedor de productos')
        db.session.add(rol_vendedor)
        db.session.commit()
        print("Rol 'vendedor' creado.")

    # Crear rol cajero si no existe
    rol_cajero = Role.query.filter_by(name='cajero').first()
    if not rol_cajero:
        rol_cajero = Role(name='cajero', description='Cajero del sistema')
        db.session.add(rol_cajero)
        db.session.commit()
        print("Rol 'cajero' creado.")

    # Verificar si ya existe el usuario
    user = User.query.filter_by(username='admin').first()
    if user:
        print("El usuario 'admin' ya existe.")
    else:
        # Crear el usuario
        user = User(
            username='admin',
            email='admin@example.com',
            first_name='Administrador',
            last_name='Sistema',
            role=rol_admin
        )
        user.set_password('123456')  # Podés cambiar la contraseña
        db.session.add(user)
        db.session.commit()
        print("Usuario 'admin' creado correctamente.")

    # Crear usuario vendedor si no existe
    user_vendedor = User.query.filter_by(username='vendedor').first()
    if user_vendedor:
        print("El usuario 'vendedor' ya existe.")
    else:
        user_vendedor = User(
            username='vendedor',
            email='vendedor@example.com',
            first_name='Vendedor',
            last_name='Sistema',
            role=rol_vendedor
        )
        user_vendedor.set_password('123456')
        db.session.add(user_vendedor)
        db.session.commit()
        print("Usuario 'vendedor' creado correctamente.")

    # Crear usuario cajero si no existe
    user_cajero = User.query.filter_by(username='cajero').first()
    if user_cajero:
        print("El usuario 'cajero' ya existe.")
    else:
        user_cajero = User(
            username='cajero',
            email='cajero@example.com',
            first_name='Cajero',
            last_name='Sistema',
            role=rol_cajero
        )
        user_cajero.set_password('123456')
        db.session.add(user_cajero)
        db.session.commit()
        print("Usuario 'cajero' creado correctamente.")
