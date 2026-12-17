import os
import secrets
from pathlib import Path
from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from database import connect, initialize
from services.booking_service import book, change_reservation, event, expire, release_seat

ROOT = Path(__file__).resolve().parent


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=secrets.token_hex(32), DATABASE=str(ROOT/'instance'/'cinema.db'), EXPIRY_MINUTES=5)
    if test_config:
        app.config.update(test_config)
    initialize(app.config['DATABASE'])

    def db():
        if 'db' not in g:
            g.db = connect(app.config['DATABASE'])
        return g.db

    @app.teardown_appcontext
    def close(_):
        if 'db' in g:
            g.db.close()

    @app.before_request
    def csrf():
        if request.remote_addr not in ('127.0.0.1','::1',None):
            abort(403)
        session.setdefault('csrf',secrets.token_urlsafe(32))
        session.setdefault('customer',1)
        if request.method == 'POST' and not secrets.compare_digest(session['csrf'],request.form.get('csrf','')):
            abort(400)

    @app.context_processor
    def common():
        return dict(csrf=session['csrf'], customer=session['customer'], mode=db().execute('SELECT mode FROM settings').fetchone()[0])

    def cleanup():
        conn=db(); conn.execute('BEGIN IMMEDIATE')
        try:
            expire(conn); conn.commit()
        except Exception:
            conn.rollback(); raise

    @app.get('/')
    def index():
        cleanup()
        shows=db().execute('SELECT s.*,h.name,(SELECT COUNT(*) FROM seats WHERE hall_id=h.id)-(SELECT COUNT(*) FROM allocations WHERE screening_id=s.id) available FROM screenings s JOIN halls h ON h.id=s.hall_id').fetchall()
        return render_template('index.html', shows=shows)

    @app.route('/booking/<int:show_id>',methods=['GET','POST'])
    def booking(show_id):
        cleanup()
        show=db().execute('SELECT s.*,h.name,h.rows FROM screenings s JOIN halls h ON h.id=s.hall_id WHERE s.id=?',(show_id,)).fetchone()
        if not show: abort(404)
        session['last_screening'] = show_id
        if request.method=='POST':
            ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            try:
                if request.form.get('release'):
                    seat_id = int(request.form['release'])
                    release_seat(db(),session['customer'],show_id,seat_id)
                    if ajax: return jsonify(ok=True, released=seat_id)
                    return redirect(url_for('booking',show_id=show_id))
                if request.form.get('group') == '1':
                    seats=[row['id'] for row in db().execute('SELECT s.id FROM seats s WHERE s.hall_id=? AND NOT EXISTS (SELECT 1 FROM allocations a WHERE a.screening_id=? AND a.seat_id=s.id) ORDER BY s.row_number,s.seat_number LIMIT 15', (show['hall_id'],show_id))]
                else:
                    seats=[int(x) for x in request.form.getlist('seats')]
                result=book(db(),session['customer'],show_id,seats,request.form.get('payment'),app.config['EXPIRY_MINUTES'])
                if 'reservation_id' in result:
                    if ajax: return jsonify(ok=True, seats=seats, reservation_id=result['reservation_id'])
                    return redirect(url_for('booking',show_id=show_id) if request.form.get('stay') == '1' else url_for('reservations'))
                if result.get('failed'):
                    if ajax: return jsonify(ok=False, error='Simulated payment failed. No seats were reserved.'), 400
                    flash('Simulated payment failed. No seats were reserved.'); return redirect(url_for('booking',show_id=show_id))
                if ajax: return jsonify(ok=False, deposit_required=True, seats=seats)
                return render_template('checkout.html',show=show,seats=seats,deposit=result['deposit_required'])
            except (ValueError,TypeError) as exc:
                if ajax: return jsonify(ok=False, error=str(exc)), 400
                flash(str(exc))
        seats=db().execute('SELECT s.*,r.status,r.customer_id FROM seats s LEFT JOIN allocations a ON a.seat_id=s.id AND a.screening_id=? LEFT JOIN reservations r ON r.id=a.reservation_id WHERE s.hall_id=? ORDER BY s.row_number,s.seat_number',(show_id,show['hall_id'])).fetchall()
        return render_template('booking.html',show=show,seats=seats)

    @app.get('/reservations')
    def reservations():
        cleanup()
        rows=db().execute("SELECT r.*,s.title,s.screening_time,h.name, (SELECT group_concat(char(64+se.row_number)||se.seat_number, ', ') FROM reservation_seats rs JOIN seats se ON se.id=rs.seat_id WHERE rs.reservation_id=r.id) seat_names, (SELECT COALESCE(SUM(amount),0) FROM payments WHERE reservation_id=r.id AND status='SUCCESS') paid FROM reservations r JOIN screenings s ON s.id=r.screening_id JOIN halls h ON h.id=s.hall_id WHERE r.customer_id=? ORDER BY r.id DESC",(session['customer'],)).fetchall()
        return render_template('reservations.html',rows=rows)

    @app.post('/reservation/<int:rid>/<action>')
    def reservation_action(rid,action):
        try: change_reservation(db(),session['customer'],rid,action); flash('Reservation updated.')
        except ValueError as exc: flash(str(exc))
        return redirect(url_for('reservations'))

    @app.get('/dashboard')
    def dashboard():
        cleanup()
        counts=db().execute("SELECT r.status,COUNT(*) n,SUM(s.price) value FROM allocations a JOIN reservations r ON r.id=a.reservation_id JOIN screenings s ON s.id=r.screening_id GROUP BY r.status").fetchall()
        totals={row['status']:dict(row) for row in counts}
        capacity=db().execute('SELECT COUNT(*) FROM seats').fetchone()[0]
        paid=db().execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='SUCCESS'").fetchone()[0]
        halls=db().execute('SELECT h.name,COUNT(DISTINCT se.id) capacity,COUNT(DISTINCT a.seat_id) occupied FROM halls h JOIN seats se ON se.hall_id=h.id LEFT JOIN screenings s ON s.hall_id=h.id LEFT JOIN allocations a ON a.screening_id=s.id AND a.seat_id=se.id GROUP BY h.id').fetchall()
        groups=db().execute("SELECT c.display_name,COUNT(DISTINCT r.id) reservations,COUNT(a.seat_id) seats FROM customers c LEFT JOIN reservations r ON r.customer_id=c.id AND r.status IN ('UNPAID','DEPOSIT_PAID','FULLY_PAID') LEFT JOIN allocations a ON a.reservation_id=r.id GROUP BY c.id").fetchall()
        events=db().execute('SELECT e.*,c.display_name FROM events e LEFT JOIN customers c ON c.id=e.customer_id ORDER BY e.id').fetchall()
        cinema1=db().execute("SELECT COUNT(*) occupied, COALESCE(SUM(CASE WHEN r.status='UNPAID' THEN 1 ELSE 0 END),0) unpaid, COALESCE(SUM(CASE WHEN r.status='UNPAID' THEN s.price ELSE 0 END),0) unpaid_value FROM allocations a JOIN reservations r ON r.id=a.reservation_id JOIN screenings s ON s.id=a.screening_id WHERE s.id=1").fetchone()
        cinema1_capacity=db().execute('SELECT COUNT(*) FROM seats WHERE hall_id=(SELECT hall_id FROM screenings WHERE id=1)').fetchone()[0]
        cinema1_paid=db().execute("SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN reservations r ON r.id=p.reservation_id WHERE r.screening_id=1 AND p.status='SUCCESS'").fetchone()[0]
        return render_template('dashboard.html',totals=totals,capacity=capacity,paid=paid,halls=halls,groups=groups,events=events,cinema1=cinema1,cinema1_capacity=cinema1_capacity,cinema1_paid=cinema1_paid)

    @app.post('/control')
    def control():
        action=request.form.get('action'); conn=db()
        if action in ('secure','insecure','reset'):
            conn.execute('BEGIN IMMEDIATE')
            try:
                for table in ('allocations','reservation_seats','payments','events','reservations'):
                    conn.execute('DELETE FROM '+table)
                if action != 'reset': conn.execute('UPDATE settings SET mode=?,clock_offset=0',(action,))
                else: conn.execute('UPDATE settings SET clock_offset=0')
                if action != 'reset': event(conn,'Security policy changed',details=action)
                conn.commit()
            except Exception: conn.rollback(); raise
        elif action in ('1','2'): session['customer']=int(action)
        elif action=='advance': conn.execute('UPDATE settings SET clock_offset=clock_offset+300')
        elif action=='clock': conn.execute('UPDATE settings SET clock_offset=0')
        elif action=='annotations': session['annotations']=not session.get('annotations',True)
        else: abort(400)
        target=request.form.get('return_to','')
        if target in ('/', '/dashboard', '/reservations', '/policy') or (target.startswith('/booking/') and target[9:].isdigit()):
            return redirect(target)
        return redirect(url_for('dashboard'))

    @app.get('/policy')
    def policy(): return render_template('policy.html')
    return app


if __name__ == '__main__':
    create_app().run(host='127.0.0.1',port=5000,debug=False)
