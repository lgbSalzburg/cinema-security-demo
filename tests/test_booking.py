import concurrent.futures
import pytest
from database import connect, initialize
from services.booking_service import book, change_reservation, expire


@pytest.fixture
def path(tmp_path):
    p=tmp_path/'test.db'; initialize(p); return p


def seats(db,hall=1):
    return [r[0] for r in db.execute('SELECT id FROM seats WHERE hall_id=? ORDER BY id',(hall,))]


@pytest.mark.parametrize('mode', ['insecure','secure'])
def test_policy_and_payments(path,mode):
    db=connect(path); db.execute('UPDATE settings SET mode=?',(mode,)); ids=seats(db)
    assert 'reservation_id' in book(db,1,1,ids[:15])
    second=book(db,1,1,ids[15:30])
    if mode=='insecure':
        assert 'reservation_id' in second
    else:
        assert second['deposit_required']==9000
        assert book(db,1,1,ids[15:30],'failed')['failed']
        assert db.execute('SELECT COUNT(*) FROM allocations').fetchone()[0]==15
        result=book(db,1,1,ids[15:30],'success')
        assert db.execute('SELECT amount FROM payments WHERE reservation_id=?',(result['reservation_id'],)).fetchone()[0]==9000
    db.close()


def test_insecure_fills_hall(path):
    db=connect(path); ids=seats(db)
    for i in range(8): assert 'reservation_id' in book(db,1,1,ids[i*15:(i+1)*15])
    assert db.execute('SELECT COUNT(*) FROM allocations').fetchone()[0]==120
    with pytest.raises(ValueError): book(db,2,1,ids[:1])


def test_secure_cross_hall_expiry_cancel(path):
    db=connect(path); db.execute("UPDATE settings SET mode='secure'")
    first=book(db,1,1,seats(db)[:15])['reservation_id']
    assert book(db,1,2,seats(db,2)[:1])['deposit_required']==600
    with pytest.raises(ValueError): change_reservation(db,2,first,'cancel')
    db.execute('UPDATE settings SET clock_offset=301'); db.execute('BEGIN IMMEDIATE'); expire(db); db.commit()
    assert db.execute('SELECT status FROM reservations WHERE id=?',(first,)).fetchone()[0]=='EXPIRED'
    assert db.execute('SELECT COUNT(*) FROM allocations').fetchone()[0]==0
    second=book(db,2,1,seats(db)[:1])['reservation_id']; change_reservation(db,2,second,'cancel')
    assert db.execute('SELECT COUNT(*) FROM allocations').fetchone()[0]==0


@pytest.mark.parametrize('bad',[[],[999999],[1,1],[-1]])
def test_invalid_seats(path,bad):
    with pytest.raises(ValueError): book(connect(path),1,1,bad)


@pytest.mark.parametrize('mode', ['insecure','secure'])
def test_race_same_seat(path,mode):
    db=connect(path); db.execute('UPDATE settings SET mode=?',(mode,)); db.close()
    def run(_):
        db=connect(path)
        try: return book(db,1,1,[1])
        except ValueError: return None
        finally: db.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(run,range(2)))
    assert sum(x is not None for x in results)==1
    assert connect(path).execute('SELECT COUNT(*) FROM allocations').fetchone()[0]==1


def test_race_cumulative_limit(path):
    db=connect(path); db.execute("UPDATE settings SET mode='secure'"); ids=seats(db); db.close()
    def run(chunk):
        conn=connect(path)
        try: return book(conn,1,1,chunk)
        finally: conn.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(run,[ids[:15],ids[15:30]]))
    assert sum('reservation_id' in x for x in results)==1
    assert sum('deposit_required' in x for x in results)==1
