from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel, Field, ConfigDict  # 引入 Field 和 ConfigDict
from datetime import datetime

# --- 1. 数据库配置 (保持不变) ---
SQLALCHEMY_DATABASE_URL = "sqlite:///./medical_app.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# --- 2. 数据库模型 (Table) (保持不变，使用下划线) ---
class AppointmentModel(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, index=True)  # DB中是 user_id
    user_name = Column(String)  # DB中是 user_name
    department_name = Column(String)  # DB中是 department_name
    book_time = Column(DateTime)  # DB中是 book_time
    status = Column(String, default="waiting")
    created_at = Column(DateTime, default=datetime.now)


Base.metadata.create_all(bind=engine)


# --- 3. Pydantic 模型 (Schema) ---
# 【关键修改】：Python变量用下划线，alias用驼峰，这样能同时满足 DB 和 前端

class AppointmentCreate(BaseModel):
    # alias="userId" 表示：前端传 JSON {"userId": "..."} 时，自动映射到 Python 的 user_id
    user_id: str = Field(alias="userId")
    user_name: str = Field(alias="userName")
    department_name: str = Field(alias="departmentName")
    book_time: datetime = Field(alias="bookTime")

    # Pydantic V2 配置：允许通过别名填充
    model_config = ConfigDict(populate_by_name=True)


class AppointmentResponse(AppointmentCreate):
    id: int
    status: str
    created_at: datetime

    # Pydantic V2 配置：
    # from_attributes=True (旧版叫orm_mode) 允许从 ORM 对象读取数据
    # populate_by_name=True 允许前端返回时使用 alias (即返回 userId 而不是 user_id)
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# --- 4. FastAPI App 设置 (保持不变) ---
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# --- 5. 接口路由 ---

# 提交预约接口
@app.post("/api/appointments", response_model=AppointmentResponse)
def create_appointment(item: AppointmentCreate, db: Session = Depends(get_db)):
    # 1. 获取今天凌晨的时间
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    # 2. 查询数据库：是否存在【同一个人】且【状态为waiting】且【时间在今天之后】的记录
    existing_appt = db.query(AppointmentModel).filter(
        AppointmentModel.user_id == item.user_id,  # 查当前用户
        AppointmentModel.status == "waiting",  # 查待诊状态
        AppointmentModel.book_time >= today_start  # 查今天及以后
    ).first()

    # 3. 如果存在，直接抛出 400 错误，阻止写入
    if existing_appt:
        raise HTTPException(
            status_code=400,
            detail=f"您已有一条 {existing_appt.book_time.strftime('%Y-%m-%d %H:%M')} 的待诊预约，请勿重复提交！"
        )

    # 4. 如果不存在，继续执行写入逻辑
    db_item = AppointmentModel(
        user_id=item.user_id,
        user_name=item.user_name,
        department_name=item.department_name,
        book_time=item.book_time,
        status="waiting"
    )
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


# 获取预约列表
@app.get("/api/appointments", response_model=list[AppointmentResponse])
def get_appointments(db: Session = Depends(get_db)):
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    # 这里的查询逻辑不用变，AppointmentModel 也就是下划线的
    appointments = db.query(AppointmentModel) \
        .filter(AppointmentModel.book_time >= today_start) \
        .order_by(AppointmentModel.book_time.asc()) \
        .all()

    # FastAPI 会自动利用 AppointmentResponse 的 alias 配置，
    # 将 user_id 转回 userId 发给前端
    return appointments


if __name__ == '__main__':
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=1200)