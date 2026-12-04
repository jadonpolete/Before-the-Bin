import importlib
import os
import tempfile
import pytest

@pytest.fixture()
def client(monkeypatch,tmp_path):
    monkeypatch.setenv('DATABASE_URL','sqlite:///'+str(tmp_path/'test.db'))
    monkeypatch.setenv('SECRET_KEY','test-secret-is-long-enough-for-flask-session-abcdef')
    monkeypatch.setenv('TEST_USERNAME','tester')
    monkeypatch.setenv('TEST_PASSWORD','correcthorsebatterystaple')
    import app as module
    module=importlib.reload(module)
    module.app.config['TESTING']=True
    with module.app.app_context(): module.db.create_all()
    with module.app.test_client() as c: yield c

def login(client):
    page=client.get('/login')
    assert page.status_code==200
    with client.session_transaction() as s: token=s['login_csrf']
    response=client.post('/login',data=dict(username='tester',password='correcthorsebatterystaple',csrf_token=token))
    assert response.status_code==302
    csrf=client.get('/api/session').json['csrf_token']
    return {'X-CSRF-Token':csrf}

def payload(**kwargs):
    data=dict(name='Celery',category='Produce',quantity=2,unit='items',purchased='2026-12-01',expires='2026-12-15',notes='')
    data.update(kwargs);return data

def test_auth_csrf_crud(client):
    assert client.get('/api/items').status_code==401
    assert client.get('/').status_code==302
    assert client.post('/login',data={'username':'tester','password':'wrong'}).status_code==403 # missing login csrf
    headers=login(client)
    assert client.post('/api/items',json=payload()).status_code==403
    created=client.post('/api/items',json=payload(),headers=headers)
    assert created.status_code==201
    item_id=created.json['item']['id']
    assert len(client.get('/api/items').json['items'])==1
    assert client.put('/api/items/'+item_id,json=payload(quantity=3),headers=headers).status_code==200
    assert client.patch('/api/items/'+item_id+'/status',json={'status':'wasted'},headers=headers).json['item']['status']=='wasted'
    assert client.delete('/api/items/'+item_id,headers=headers).status_code==200
    assert not client.get('/api/items').json['items']

def test_validation(client):
    headers=login(client)
    for bad in [payload(quantity=-3),payload(category='Admin'),payload(expires='2026-02-31'),payload(expires='2026-11-01'),payload(name=''),payload(status='wasted'),payload(quantity='NaN')]:
        assert client.post('/api/items',json=bad,headers=headers).status_code==400
    assert client.get('/api/items').json['items']==[]

def test_sql_injection_is_data(client):
    headers=login(client)
    result=client.post('/api/items',json=payload(name="x' OR 1=1 --"),headers=headers)
    assert result.status_code==201
    assert client.get('/api/items').json['items'][0]['name']=="x' OR 1=1 --"
