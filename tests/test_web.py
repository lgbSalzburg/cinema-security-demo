import re
from app import create_app


def test_web_flow(tmp_path):
    app=create_app({'TESTING':True,'DATABASE':str(tmp_path/'web.db'),'SECRET_KEY':'test'})
    client=app.test_client()
    page=client.get('/')
    assert page.status_code==200 and b'Cinema 1' in page.data
    booking=client.get('/booking/1')
    assert booking.status_code==200
    token=re.search(rb'name="csrf" value="([^"]+)',booking.data).group(1).decode()
    response=client.post('/booking/1',data={'csrf':token,'seats':['1','2'],'price':'0'},follow_redirects=True)
    assert response.status_code==200 and b'24.00' in response.data
    assert client.get('/dashboard').status_code==200
    assert client.get('/policy').status_code==200
    assert client.post('/control',data={'action':'secure'}).status_code==400
    assert client.post('/control',data={'csrf':token,'action':'secure'}).status_code==302
    assert b'SECURE DESIGN' in client.get('/').data
    assert b'No reservations yet' in client.get('/reservations').data


def test_single_seat_returns_to_booking(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'single.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    page = client.get('/booking/1')
    token = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
    response = client.post('/booking/1', data={'csrf': token, 'seats': '1', 'stay': '1'}, follow_redirects=True)
    assert response.request.path == '/booking/1'
    assert b'Reservation confirmed' not in response.data
    assert b'Seat A1, unpaid' in response.data
    assert b'<button type="submit" class="seat available" name="seats"' in response.data


def test_group_button_reserves_available_seats(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'group.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    page = client.get('/booking/1')
    token = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
    response = client.post('/booking/1', data={'csrf': token, 'group': '1', 'stay': '1'}, follow_redirects=True)
    assert b'Reservation confirmed' not in response.data
    assert response.data.count(b', unpaid') == 15


def test_ajax_booking_and_customer_colors(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'ajax.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    page = client.get('/booking/1')
    token = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
    response = client.post('/booking/1', data={'csrf': token, 'seats': '1'}, headers={'X-Requested-With': 'XMLHttpRequest'})
    assert response.json['ok'] and response.json['seats'] == [1]
    assert b'class="seat mine" name="release" value="1"' in client.get('/booking/1').data
    released = client.post('/booking/1', data={'csrf': token, 'release': '1'}, headers={'X-Requested-With': 'XMLHttpRequest'})
    assert released.json['released'] == 1
    assert b'class="seat available" name="seats" value="1"' in client.get('/booking/1').data
    client.post('/booking/1', data={'csrf': token, 'seats': '1'}, headers={'X-Requested-With': 'XMLHttpRequest'})
    client.post('/control', data={'csrf': token, 'action': '2'})
    assert b'class="seat UNPAID" name="seats" value="1"' in client.get('/booking/1').data
    response = client.post('/booking/1', data={'csrf': token, 'seats': '1'}, headers={'X-Requested-With': 'XMLHttpRequest'})
    assert response.status_code == 400 and not response.json['ok']


def test_release_one_seat_from_group(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'release.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    page = client.get('/booking/1')
    token = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
    client.post('/booking/1', data={'csrf': token, 'group': '1'})
    response = client.post('/booking/1', data={'csrf': token, 'release': '1'}, headers={'X-Requested-With': 'XMLHttpRequest'})
    assert response.json['released'] == 1
    reservations = client.get('/reservations').data
    assert b'168.00' in reservations and b'(14)' in reservations


def test_dashboard_refresh_reflects_bookings_and_expiry(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'dashboard.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    page = client.get('/booking/1')
    token = re.search(rb'name="csrf" value="([^"]+)', page.data).group(1).decode()
    client.post('/control', data={'csrf': token, 'action': 'secure'})
    client.post('/booking/1', data={'csrf': token, 'seats': '1'})
    dashboard = client.get('/dashboard').data
    assert b'id="dashboard-data"' in dashboard
    assert b'<b>1</b>Unpaid seats' in dashboard
    client.post('/control', data={'csrf': token, 'action': 'advance'})
    dashboard = client.get('/dashboard').data
    assert b'<b>0</b>Unpaid seats' in dashboard
    assert b'Reservation expired' in dashboard


def test_presentation_switch_returns_to_last_screening(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'navigation.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    client.get('/booking/2')
    dashboard = client.get('/dashboard').data
    assert b'href="/booking/2"' in dashboard
    assert b'aria-current="page">Dashboard' in dashboard
    booking = client.get('/booking/2').data
    assert b'aria-current="page">Seat reservations' in booking


def test_full_presentation_flow(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path/'presentation.db'), 'SECRET_KEY': 'test'})
    client = app.test_client()
    token = re.search(rb'name="csrf" value="([^"]+)', client.get('/booking/1').data).group(1).decode()
    ajax = {'X-Requested-With': 'XMLHttpRequest'}
    for _ in range(8):
        response = client.post('/booking/1', data={'csrf': token, 'group': '1'}, headers=ajax)
        assert response.json['ok'] and len(response.json['seats']) == 15
    dashboard = client.get('/dashboard').data
    assert b'<b>120</b>Seats reserved without payment' in dashboard
    assert '€1440.00'.encode() in dashboard and '€0.00'.encode() in dashboard
    client.post('/control', data={'csrf': token, 'action': '2'})
    assert client.post('/booking/1', data={'csrf': token, 'seats': '1'}, headers=ajax).status_code == 400
    client.post('/control', data={'csrf': token, 'action': 'secure'})
    client.post('/control', data={'csrf': token, 'action': '1'})
    assert client.post('/booking/1', data={'csrf': token, 'group': '1'}, headers=ajax).json['ok']
    decision = client.post('/booking/1', data={'csrf': token, 'group': '1'}, headers=ajax).json
    assert decision['deposit_required'] and len(decision['seats']) == 15
    checkout = client.post('/booking/1', data={'csrf': token, 'seats': decision['seats']})
    assert '€90.00'.encode() in checkout.data
    assert b'<b>105</b>Seats still available' in client.get('/dashboard').data
    failed = client.post('/booking/1', data={'csrf': token, 'seats': decision['seats'], 'payment': 'failed'}, follow_redirects=True)
    assert b'No seats were reserved' in failed.data
    assert b'<b>105</b>Seats still available' in client.get('/dashboard').data
    paid = client.post('/booking/1', data={'csrf': token, 'seats': decision['seats'], 'payment': 'success'}, follow_redirects=True)
    assert b'DEPOSIT_PAID' in paid.data
    dashboard = client.get('/dashboard').data
    assert b'<b>90</b>Seats still available' in dashboard
    assert '€90.00'.encode() in dashboard
    client.post('/control', data={'csrf': token, 'action': '2'})
    assert client.post('/booking/1', data={'csrf': token, 'seats': '31'}, headers=ajax).json['ok']
    client.post('/control', data={'csrf': token, 'action': 'reset'})
    dashboard = client.get('/dashboard').data
    assert b'<b>120</b>Seats still available' in dashboard
    assert b'Reservation accepted' not in dashboard
