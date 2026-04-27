from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, TextAreaField, SelectField, IntegerField, FloatField, DateField, TimeField, DecimalField
from wtforms.validators import DataRequired, Length, Email, EqualTo, ValidationError, NumberRange
from app.models import User, BookCategory

class LoginForm(FlaskForm):
    username = StringField('用户名/邮箱', validators=[DataRequired(), Length(1, 64)])
    password = PasswordField('密码', validators=[DataRequired()])
    remember_me = BooleanField('记住我')
    submit = SubmitField('登录')

class RegistrationForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(1, 64)])
    email = StringField('邮箱', validators=[DataRequired(), Length(1, 120), Email()])
    name = StringField('姓名', validators=[DataRequired(), Length(1, 64)])
    phone = StringField('联系电话', validators=[Length(0, 20)])
    password = PasswordField('密码', validators=[DataRequired(), Length(6, 128)])
    password2 = PasswordField('确认密码', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('注册')
    
    def validate_username(self, field):
        if User.query.filter_by(username=field.data).first():
            raise ValidationError('用户名已被使用。')
    
    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError('邮箱已被注册。')

class ChangePasswordForm(FlaskForm):
    old_password = PasswordField('原密码', validators=[DataRequired()])
    new_password = PasswordField('新密码', validators=[DataRequired(), Length(6, 128)])
    new_password2 = PasswordField('确认新密码', validators=[DataRequired(), EqualTo('new_password')])
    submit = SubmitField('修改密码')

class BookRecommendationForm(FlaskForm):
    isbn = StringField('ISBN', validators=[Length(0, 13)])
    title = StringField('书名', validators=[DataRequired(), Length(1, 256)])
    author = StringField('作者', validators=[Length(0, 128)])
    publisher = StringField('出版社', validators=[Length(0, 128)])
    reason = TextAreaField('荐购理由', validators=[DataRequired()])
    submit = SubmitField('提交荐购')

class BookForm(FlaskForm):
    isbn = StringField('ISBN', validators=[DataRequired(), Length(1, 13)])
    title = StringField('书名', validators=[DataRequired(), Length(1, 256)])
    author = StringField('作者', validators=[DataRequired(), Length(1, 128)])
    publisher = StringField('出版社', validators=[Length(0, 128)])
    publish_date = DateField('出版日期', format='%Y-%m-%d')
    category_id = SelectField('图书类别', coerce=int, validators=[DataRequired()])
    price = DecimalField('价格', validators=[NumberRange(min=0)])
    pages = IntegerField('页数', validators=[NumberRange(min=0)])
    description = TextAreaField('简介')
    total_copies = IntegerField('总册数', validators=[DataRequired(), NumberRange(min=1)])
    status = SelectField('状态', choices=[
        ('available', '可借'),
        ('unavailable', '不可借')
    ])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(BookForm, self).__init__(*args, **kwargs)
        self.category_id.choices = [
            (cat.id, f'{cat.code} - {cat.name}')
            for cat in BookCategory.query.order_by(BookCategory.code).all()
        ]

class BudgetForm(FlaskForm):
    name = StringField('预算名称', validators=[DataRequired(), Length(1, 128)])
    fiscal_year = IntegerField('财政年度', validators=[DataRequired()])
    category_id = SelectField('图书类别', coerce=int, validators=[DataRequired()])
    total_amount = DecimalField('总金额', validators=[DataRequired(), NumberRange(min=0)])
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(BudgetForm, self).__init__(*args, **kwargs)
        self.category_id.choices = [(0, '所有类别')] + [
            (cat.id, f'{cat.code} - {cat.name}')
            for cat in BookCategory.query.order_by(BookCategory.code).all()
        ]

class PurchaseOrderForm(FlaskForm):
    isbn = StringField('ISBN', validators=[DataRequired(), Length(1, 13)])
    title = StringField('书名', validators=[DataRequired(), Length(1, 256)])
    author = StringField('作者', validators=[Length(0, 128)])
    publisher = StringField('出版社', validators=[Length(0, 128)])
    category_id = SelectField('图书类别', coerce=int, validators=[DataRequired()])
    quantity = IntegerField('采购数量', validators=[DataRequired(), NumberRange(min=1)])
    unit_price = DecimalField('单价', validators=[DataRequired(), NumberRange(min=0)])
    budget_id = SelectField('预算', coerce=int, validators=[DataRequired()])
    supplier = StringField('供应商', validators=[Length(0, 128)])
    submit = SubmitField('提交订单')
    
    def __init__(self, *args, **kwargs):
        super(PurchaseOrderForm, self).__init__(*args, **kwargs)
        from app.models import Budget
        self.category_id.choices = [
            (cat.id, f'{cat.code} - {cat.name}')
            for cat in BookCategory.query.order_by(BookCategory.code).all()
        ]
        self.budget_id.choices = [
            (budget.id, f'{budget.name} (剩余: {budget.get_available_amount()})')
            for budget in Budget.query.all()
        ]

class DigitalWorkForm(FlaskForm):
    work_type = SelectField('作品类型', choices=[
        ('note', '读书笔记'),
        ('review', '书评')
    ], validators=[DataRequired()])
    title = StringField('标题', validators=[DataRequired(), Length(1, 256)])
    content = TextAreaField('内容', validators=[DataRequired()])
    book_isbn = StringField('关联图书ISBN', validators=[Length(0, 13)])
    book_title = StringField('关联图书书名', validators=[Length(0, 256)])
    submit = SubmitField('提交')

class StudyRoomForm(FlaskForm):
    room_number = StringField('房间号', validators=[DataRequired(), Length(1, 32)])
    name = StringField('房间名称', validators=[DataRequired(), Length(1, 128)])
    capacity = IntegerField('容纳人数', validators=[DataRequired(), NumberRange(min=1)])
    floor = IntegerField('楼层', validators=[NumberRange(min=0)])
    description = TextAreaField('描述')
    min_people = IntegerField('最少预约人数', validators=[DataRequired(), NumberRange(min=1)])
    max_reservation_hours = IntegerField('最大预约时长(小时)', validators=[DataRequired(), NumberRange(min=1)])
    submit = SubmitField('保存')

class ReservationForm(FlaskForm):
    room_id = SelectField('研修间', coerce=int, validators=[DataRequired()])
    reservation_date = DateField('预约日期', validators=[DataRequired()])
    start_time = TimeField('开始时间', validators=[DataRequired()])
    end_time = TimeField('结束时间', validators=[DataRequired()])
    number_of_people = IntegerField('人数', validators=[DataRequired(), NumberRange(min=1)])
    submit = SubmitField('预约')
    
    def __init__(self, *args, **kwargs):
        super(ReservationForm, self).__init__(*args, **kwargs)
        from app.models import StudyRoom
        self.room_id.choices = [
            (room.id, f'{room.room_number} - {room.name} (容纳{room.capacity}人)')
            for room in StudyRoom.query.filter_by(is_active=True).all()
        ]

class SeatForm(FlaskForm):
    seat_number = StringField('座位号', validators=[DataRequired(), Length(1, 32)])
    floor = IntegerField('楼层', validators=[NumberRange(min=0)])
    area = StringField('区域', validators=[Length(0, 64)])
    has_power = BooleanField('有电源')
    has_network = BooleanField('有网络')
    submit = SubmitField('保存')

class SeatReservationForm(FlaskForm):
    seat_id = SelectField('座位', coerce=int, validators=[DataRequired()])
    reservation_date = DateField('预约日期', validators=[DataRequired()])
    start_time = TimeField('开始时间', validators=[DataRequired()])
    end_time = TimeField('结束时间', validators=[DataRequired()])
    submit = SubmitField('预约')
    
    def __init__(self, *args, **kwargs):
        super(SeatReservationForm, self).__init__(*args, **kwargs)
        from app.models import Seat
        self.seat_id.choices = [
            (seat.id, f'{seat.seat_number} - {seat.area or "无区域"}')
            for seat in Seat.query.filter_by(is_active=True).all()
        ]

class BookCategoryForm(FlaskForm):
    code = StringField('分类号', validators=[DataRequired(), Length(1, 16)])
    name = StringField('分类名称', validators=[DataRequired(), Length(1, 128)])
    description = TextAreaField('描述')
    parent_id = SelectField('父分类', coerce=int)
    submit = SubmitField('保存')
    
    def __init__(self, *args, **kwargs):
        super(BookCategoryForm, self).__init__(*args, **kwargs)
        self.parent_id.choices = [(0, '无（根分类）')] + [
            (cat.id, f'{cat.code} - {cat.name}')
            for cat in BookCategory.query.filter_by(parent_id=None).all()
        ]

class MessageForm(FlaskForm):
    recipient = SelectField('收件人', coerce=int, validators=[DataRequired()])
    subject = StringField('主题', validators=[DataRequired(), Length(1, 256)])
    body = TextAreaField('内容', validators=[DataRequired()])
    submit = SubmitField('发送')
    
    def __init__(self, *args, **kwargs):
        super(MessageForm, self).__init__(*args, **kwargs)
        self.recipient.choices = [
            (user.id, f'{user.username} - {user.name}')
            for user in User.query.order_by(User.username).all()
        ]
