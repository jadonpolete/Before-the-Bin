"""Before the Bin Flask/MySQL prototype with a single shared tester login.
Run only behind TLS if remotely accessible. No per-user inventory isolation.
"""
import hmac
import os
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps
from uuid import uuid4

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, Index
from werkzeug.exceptions import HTTPException

load_dotenv()
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY'),
    SQLALCHEMY_DATABASE_URI=os.environ.get('DATABASE_URL'),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('HTTPS_ENABLED', 'false').lower() == 'true',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=16 * 1024,
)
if not app.config['SECRET_KEY'] or len(app.config['SECRET_KEY']) < 32:
    raise RuntimeError('Set a random SECRET_KEY of at least 32 characters in .env')
if not app.config['SQLALCHEMY_DATABASE_URI']:
    raise RuntimeError('Set DATABASE_URL in .env')
if not os.environ.get('TEST_PASSWORD') or len(os.environ['TEST_PASSWORD']) < 12:
    raise RuntimeError('Set TEST_PASSWORD of at least 12 characters in .env')
if not os.environ.get('TEST_USERNAME'):
    raise RuntimeError('Set TEST_USERNAME in .env')
db = SQLAlchemy(app)
CATEGORIES = {'Produce','Dairy','Protein','Bakery','Pantry','Frozen','Other'}
STATUSES = {'active','consumed','wasted'}

class FoodItem(db.Model):
    __tablename__='food_items'
    id=db.Column(db.String(64),primary_key=True)
    name=db.Column(db.String(100),nullable=False)
    category=db.Column(db.String(20),nullable=False,index=True)
    quantity=db.Column(db.Numeric(10,2),nullable=False)
    unit=db.Column(db.String(30),nullable=False)
    purchased=db.Column(db.Date,nullable=False)
    expires=db.Column(db.Date,nullable=False,index=True)
    notes=db.Column(db.String(500),nullable=False,default='')
    status=db.Column(db.String(20),nullable=False,default='active')
    completed_at=db.Column(db.Date,nullable=True)
    updated_at=db.Column(db.DateTime(timezone=True),nullable=False,default=lambda:datetime.now(timezone.utc))
    __table_args__=(
        CheckConstraint('quantity > 0',name='positive_quantity'),
        Index('ix_items_status_expiry','status','expires'),
    )
    def serialize(self):
        return dict(id=self.id,name=self.name,category=self.category,quantity=float(self.quantity),
                    unit=self.unit,purchased=self.purchased.isoformat(),expires=self.expires.isoformat(),
                    notes=self.notes,status=self.status,
                    completedAt=self.completed_at.isoformat() if self.completed_at else None,
                    updatedAt=int(self.updated_at.replace(tzinfo=timezone.utc).timestamp()*1000))

@app.after_request
def security_headers(response):
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Cache-Control']='no-store'
    return response

def login_required(fn):
    @wraps(fn)
    def wrapped(*args,**kwargs):
        if not session.get('authenticated'):
            if request.path.startswith('/api/'):
                return jsonify(error='Authentication required'),401
            return redirect(url_for('login'))
        return fn(*args,**kwargs)
    return wrapped

@app.before_request
def require_csrf():
    if request.method in ('POST','PUT','PATCH','DELETE') and request.path.startswith('/api/'):
        sent=request.headers.get('X-CSRF-Token','')
        expected=session.get('csrf_token','')
        if not expected or not hmac.compare_digest(sent,expected):
            return jsonify(error='Invalid CSRF token'),403

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='GET':
        session.setdefault('login_csrf',secrets.token_urlsafe(24))
        return render_template('login.html',csrf_token=session['login_csrf'],error=None)
    submitted=request.form.get('csrf_token','')
    expected=session.get('login_csrf','')
    if not expected or not hmac.compare_digest(submitted,expected):
        return render_template('login.html',csrf_token=session.setdefault('login_csrf',secrets.token_urlsafe(24)),error='Invalid form token.'),403
    u=request.form.get('username','');p=request.form.get('password','')
    ok=(hmac.compare_digest(u,os.environ['TEST_USERNAME']) and hmac.compare_digest(p,os.environ['TEST_PASSWORD']))
    if not ok:
        # Simplified testing login: use a reverse-proxy/IP rate limiter before internet exposure.
        time.sleep(.15)
        return render_template('login.html',csrf_token=expected,error='Invalid username or password.'),401
    session.clear()
    session['authenticated']=True
    session['csrf_token']=secrets.token_urlsafe(32)
    session.permanent=True
    return redirect(url_for('index'))

@app.route('/logout',methods=['POST'])
@login_required
def logout():
    token=request.form.get('csrf_token','')
    if not token or not hmac.compare_digest(token,session.get('csrf_token','')):
        return 'Invalid CSRF token',403
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.get('/health')
def health():
    return jsonify(status='up')

@app.get('/api/session')
@login_required
def session_info():
    return jsonify(csrf_token=session['csrf_token'])

def parse_item(data):
    if not isinstance(data,dict):
        raise ValueError('JSON object required')
    allowed={'name','category','quantity','unit','purchased','expires','notes'}
    if set(data)-allowed:
        raise ValueError('Unexpected fields: '+', '.join(sorted(set(data)-allowed)))
    name=data.get('name')
    category=data.get('category')
    unit=data.get('unit')
    notes=data.get('notes','')
    if not isinstance(name,str) or not (1<=len(name.strip())<=100):
        raise ValueError('Name must be 1–100 characters')
    if not isinstance(category,str) or category not in CATEGORIES:
        raise ValueError('Invalid food category')
    if not isinstance(unit,str) or not (1<=len(unit.strip())<=30):
        raise ValueError('Unit must be 1–30 characters')
    if not isinstance(notes,str) or len(notes)>500:
        raise ValueError('Notes cannot exceed 500 characters')
    try:
        qty=Decimal(str(data.get('quantity')))
    except (InvalidOperation,TypeError,ValueError):
        raise ValueError('Invalid quantity')
    if not qty.is_finite() or qty<=0 or qty>99999999 or qty.as_tuple().exponent<-2:
        raise ValueError('Quantity must be positive with at most 2 decimals')
    dates=[]
    for field in ('purchased','expires'):
        value=data.get(field)
        if not isinstance(value,str) or len(value)!=10:
            raise ValueError(f'Invalid {field} date')
        try: dates.append(date.fromisoformat(value))
        except ValueError: raise ValueError(f'Invalid {field} date')
    if dates[0]>dates[1]:
        raise ValueError('Expiration date cannot precede purchase date')
    return dict(name=name.strip(),category=category,quantity=qty,unit=unit.strip(),
                notes=notes.strip(),purchased=dates[0],expires=dates[1])

def json_payload():
    if not request.is_json:
        return None
    return request.get_json(silent=True)

@app.errorhandler(404)
def not_found(_):
    return jsonify(error='Not found'),404

@app.errorhandler(413)
def too_large(_):
    return jsonify(error='Request too large'),413

@app.errorhandler(Exception)
def error_handler(exc):
    if isinstance(exc,HTTPException):
        return jsonify(error=exc.description),exc.code
    app.logger.exception('Internal error')
    return jsonify(error='Internal server error'),500

@app.get('/api/items')
@login_required
def list_items():
    return jsonify(items=[x.serialize() for x in FoodItem.query.order_by(FoodItem.updated_at.desc()).all()])

@app.post('/api/items')
@login_required
def create_item():
    try: payload=parse_item(json_payload())
    except ValueError as exc: return jsonify(error=str(exc)),400
    obj=FoodItem(id='item-'+uuid4().hex,**payload)
    db.session.add(obj);db.session.commit()
    return jsonify(item=obj.serialize()),201

@app.put('/api/items/<string:item_id>')
@login_required
def update_item(item_id):
    obj=db.session.get(FoodItem,item_id)
    if obj is None: return jsonify(error='Food item not found'),404
    try: payload=parse_item(json_payload())
    except ValueError as exc: return jsonify(error=str(exc)),400
    for key,value in payload.items(): setattr(obj,key,value)
    obj.updated_at=datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(item=obj.serialize())

@app.patch('/api/items/<string:item_id>/status')
@login_required
def change_status(item_id):
    obj=db.session.get(FoodItem,item_id)
    if obj is None: return jsonify(error='Food item not found'),404
    data=json_payload()
    if not isinstance(data,dict) or set(data)!={'status'} or not isinstance(data.get('status'),str) or data.get('status') not in STATUSES:
        return jsonify(error='Invalid status'),400
    obj.status=data['status']
    obj.completed_at=date.today() if obj.status!='active' else None
    obj.updated_at=datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(item=obj.serialize())

@app.delete('/api/items/<string:item_id>')
@login_required
def delete_item(item_id):
    obj=db.session.get(FoodItem,item_id)
    if obj is None: return jsonify(error='Food item not found'),404
    db.session.delete(obj);db.session.commit()
    return jsonify(ok=True)

@app.delete('/api/items')
@login_required
def clear_items():
    db.session.query(FoodItem).delete()
    db.session.commit()
    return jsonify(ok=True)

def make_demo():
    today=date.today()
    rows=[
      ('Organic milk','Dairy',1,'packages',1,'active'),
      ('Baby spinach','Produce',1,'packages',-2,'active'),
      ('Strawberries','Produce',2,'packages',2,'active'),
      ('Sourdough bread','Bakery',1,'packages',3,'active'),
      ('Greek yogurt','Dairy',4,'items',5,'active'),
      ('Large eggs','Protein',12,'items',7,'active'),
      ('Chicken breast','Protein',2,'lbs',10,'active'),
      ('Broccoli','Produce',2,'items',12,'active'),
      ('Cheddar cheese','Dairy',1,'packages',17,'active'),
      ('Honeycrisp apples','Produce',5,'items',20,'active'),
      ('Brown rice','Pantry',1,'packages',120,'active'),
      ('Frozen peas','Frozen',2,'packages',95,'active'),
      ('Bananas','Produce',4,'items',-1,'consumed'),
      ('Rolled oats','Pantry',1,'packages',20,'consumed'),
      ('Pasta','Pantry',2,'packages',30,'consumed'),
      ('Oranges','Produce',3,'items',0,'consumed'),
      ('Romaine lettuce','Produce',1,'items',-4,'wasted'),
      ('Tomatoes','Produce',3,'items',-2,'wasted'),
      ('Bagels','Bakery',1,'packages',-3,'wasted'),
    ]
    for name,category,qty,unit,days,status in rows:
        exp=today+timedelta(days=days)
        purchased=min(today-timedelta(days=5),exp)
        db.session.add(FoodItem(id='item-'+uuid4().hex,name=name,category=category,quantity=qty,
                unit=unit,purchased=purchased,expires=exp,status=status,
                completed_at=today if status!='active' else None,notes=''))

@app.post('/api/reset-demo')
@login_required
def reset_demo():
    db.session.query(FoodItem).delete()
    make_demo()
    db.session.commit()
    return jsonify(ok=True)

@app.cli.command('init-db')
def init_db():
    """Create application tables in configured database."""
    db.create_all()
    print('Tables created.')

@app.cli.command('seed-demo')
def seed_demo():
    """Load demonstration data, overwriting existing food records."""
    db.create_all()
    db.session.query(FoodItem).delete()
    make_demo()
    db.session.commit()
    print('Demo records inserted.')

if __name__=='__main__':
    # Local-only development; use gunicorn behind HTTPS reverse proxy for remote access.
    app.run(host='127.0.0.1',port=int(os.getenv('PORT','5000')),debug=False)
