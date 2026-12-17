from datetime import datetime, timedelta, timezone
from .booking_policy import Context, InsecureBookingPolicy, SecureBookingPolicy


def now(db):
    offset = db.execute('SELECT clock_offset FROM settings WHERE id=1').fetchone()[0]
    return datetime.now(timezone.utc) + timedelta(seconds=offset)


def stamp(dt):
    return dt.isoformat(timespec='microseconds')


def event(db, kind, customer=None, reservation=None, details=''):
    mode = db.execute('SELECT mode FROM settings WHERE id=1').fetchone()[0]
    db.execute('INSERT INTO events(timestamp,customer_id,event_type,mode,reservation_id,details) VALUES(?,?,?,?,?,?)', (stamp(now(db)),customer,kind,mode,reservation,details))


def expire(db):
    rows = db.execute("SELECT id,customer_id FROM reservations WHERE status='UNPAID' AND expires_at IS NOT NULL AND expires_at<=?", (stamp(now(db)),)).fetchall()
    for row in rows:
        db.execute('DELETE FROM allocations WHERE reservation_id=?', (row['id'],))
        db.execute("UPDATE reservations SET status='EXPIRED' WHERE id=?", (row['id'],))
        event(db,'Reservation expired',row['customer_id'],row['id'])


def book(db, customer, screening, seats, payment=None, expiry_minutes=5):
    if customer not in (1,2) or not isinstance(screening,int) or not isinstance(seats,list) or not seats or any(type(x) is not int or x <= 0 for x in seats) or len(set(seats)) != len(seats):
        raise ValueError('Invalid customer, screening or seat selection.')
    db.execute('BEGIN IMMEDIATE')
    try:
        expire(db)
        show = db.execute('SELECT * FROM screenings WHERE id=?',(screening,)).fetchone()
        if not show:
            raise ValueError('Screening not found.')
        marks = ','.join('?' for _ in seats)
        valid = db.execute(f'SELECT COUNT(*) FROM seats WHERE hall_id=? AND id IN ({marks})',(show['hall_id'],*seats)).fetchone()[0]
        occupied = db.execute(f'SELECT COUNT(*) FROM allocations WHERE screening_id=? AND seat_id IN ({marks})',(screening,*seats)).fetchone()[0]
        if valid != len(seats) or occupied:
            raise ValueError('Invalid or unavailable seats.')
        existing = db.execute("SELECT COUNT(*) FROM allocations a JOIN reservations r ON r.id=a.reservation_id WHERE r.customer_id=? AND r.status='UNPAID'",(customer,)).fetchone()[0]
        mode = db.execute('SELECT mode FROM settings WHERE id=1').fetchone()[0]
        decision = (SecureBookingPolicy() if mode == 'secure' else InsecureBookingPolicy()).evaluate(Context(len(seats),existing,show['price']))
        detail = f'Requested {len(seats)} seats; existing unpaid: {existing}; {decision.reason}.'
        event(db,'Reservation requested',customer,details=detail)
        if decision.deposit_required and payment != 'success':
            event(db,'Simulated payment failed' if payment == 'failed' else 'Deposit required',customer,details=detail)
            db.commit()
            return {'deposit_required': decision.deposit_cents, 'failed': payment == 'failed'}
        timestamp = now(db)
        expires = stamp(timestamp + timedelta(minutes=expiry_minutes)) if mode == 'secure' and not decision.deposit_required else None
        status = 'DEPOSIT_PAID' if decision.deposit_required else 'UNPAID'
        cur = db.execute('INSERT INTO reservations(customer_id,screening_id,status,created_at,expires_at,total,deposit) VALUES(?,?,?,?,?,?,?)',(customer,screening,status,stamp(timestamp),expires,len(seats)*show['price'],decision.deposit_cents))
        rid = cur.lastrowid
        for seat in seats:
            db.execute('INSERT INTO reservation_seats VALUES(?,?,?)',(rid,screening,seat))
            db.execute('INSERT INTO allocations VALUES(?,?,?)',(screening,seat,rid))
        if decision.deposit_required:
            db.execute("INSERT INTO payments(reservation_id,amount,kind,status,created_at) VALUES(?,?,'DEPOSIT','SUCCESS',?)",(rid,decision.deposit_cents,stamp(timestamp)))
            event(db,'Simulated payment accepted',customer,rid,detail)
        event(db,'Reservation accepted',customer,rid,detail)
        db.commit()
        return {'reservation_id': rid}
    except Exception:
        db.rollback()
        raise


def change_reservation(db, customer, rid, action):
    db.execute('BEGIN IMMEDIATE')
    try:
        expire(db)
        row = db.execute('SELECT * FROM reservations WHERE id=? AND customer_id=?',(rid,customer)).fetchone()
        if not row or row['status'] not in ('UNPAID','DEPOSIT_PAID'):
            raise ValueError('Reservation unavailable or no longer active.')
        if action == 'cancel':
            db.execute('DELETE FROM allocations WHERE reservation_id=?',(rid,))
            db.execute("UPDATE reservations SET status='CANCELLED' WHERE id=?",(rid,))
            event(db,'Reservation cancelled',customer,rid)
        elif action == 'pay':
            paid = db.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE reservation_id=? AND status='SUCCESS'",(rid,)).fetchone()[0]
            db.execute("INSERT INTO payments(reservation_id,amount,kind,status,created_at) VALUES(?,?,'BALANCE','SUCCESS',?)",(rid,row['total']-paid,stamp(now(db))))
            db.execute("UPDATE reservations SET status='FULLY_PAID',expires_at=NULL WHERE id=?",(rid,))
            event(db,'Simulated payment accepted',customer,rid)
        else:
            raise ValueError('Invalid action.')
        db.commit()
    except Exception:
        db.rollback()
        raise


def release_seat(db, customer, screening, seat):
    db.execute('BEGIN IMMEDIATE')
    try:
        expire(db)
        row = db.execute("SELECT r.id,r.status,s.price FROM allocations a JOIN reservations r ON r.id=a.reservation_id JOIN screenings s ON s.id=r.screening_id WHERE a.screening_id=? AND a.seat_id=? AND r.customer_id=?", (screening,seat,customer)).fetchone()
        if not row:
            raise ValueError('This seat is no longer reserved by you.')
        if row['status'] != 'UNPAID':
            raise ValueError('Paid seats cannot be released individually; see My reservations.')
        rid = row['id']
        count = db.execute('SELECT COUNT(*) FROM allocations WHERE reservation_id=?',(rid,)).fetchone()[0]
        db.execute('DELETE FROM allocations WHERE screening_id=? AND seat_id=?',(screening,seat))
        if count == 1:
            db.execute("UPDATE reservations SET status='CANCELLED' WHERE id=?",(rid,))
            event(db,'Reservation cancelled',customer,rid,'Last unpaid seat released.')
        else:
            db.execute('DELETE FROM reservation_seats WHERE reservation_id=? AND seat_id=?',(rid,seat))
            db.execute('UPDATE reservations SET total=total-? WHERE id=?',(row['price'],rid))
            event(db,'Seat released',customer,rid,f'Seat {seat} removed from unpaid reservation.')
        db.commit()
    except Exception:
        db.rollback()
        raise
