from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
import models, schemas, auth, database

import logging
from sqlalchemy import text
from time import time
from fastapi import Request

app = FastAPI(title="Grade Management System")

# настраиваем логгер для записи событий в файл (для 2 задания)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler("system_events.log"),
        logging.StreamHandler()
    ]
)

sys_logger = logging.getLogger("app_logger")
sys_logger.setLevel(logging.INFO)

# Чтобы логгер не дублировал записи, проверяем, есть ли уже обработчики
if not sys_logger.handlers:
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    
    # Запись в файл
    file_handler = logging.FileHandler("system_events.log", mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)
    sys_logger.addHandler(file_handler)
    
    # Вывод в консоль
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    sys_logger.addHandler(stream_handler)

# перехватываем каждый запрос, считаем время и логируем
@app.middleware("http")
async def metrics_and_logging_middleware(request: Request, call_next):
    t_start = time()
    
    # пишем, куда пошел запрос
    sys_logger.info(f"New request: {request.method} {request.url.path}")
    
    response = await call_next(request)
    
    # считаем метрику
    t_end = time()
    exec_time = t_end - t_start
    
    # отдаем время ответа прямо в заголовках
    response.headers["X-Response-Time"] = f"{exec_time:.5f}"
    
    sys_logger.info(f"Done: {request.method} {request.url.path} | Status: {response.status_code} | Time: {exec_time:.5f}s")
    
    return response

# задание 3 проверка работы системы
@app.get("/system/health", tags=["Monitoring"])
def check_health(db: Session = Depends(database.get_db)):
    try:
        # именно так: db.execute(text("SELECT 1"))
        db.execute(text("SELECT 1")) 
        return {"app_status": "working", "db_connection": "ok"}
    except Exception as error:
        sys_logger.error(f"DB Connection failed: {error}")
        raise HTTPException(status_code=503, detail="Database is down")

# инициализация БД
models.Base.metadata.create_all(bind=database.engine)

@app.post("/token")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    # Теперь Swagger будет отправлять данные правильно
    if form_data.username == "teacher" and form_data.password == "123":
        return {"access_token": auth.create_access_token({"sub": "teacher", "role": "Teacher"}), "token_type": "bearer"}
    raise HTTPException(status_code=400, detail="Incorrect login or password")

@app.post("/grades/", response_model=schemas.GradeResponse)
def create_grade(
    grade: schemas.GradeCreate, 
    db: Session = Depends(database.get_db),
    current_user: dict = Depends(auth.get_current_user)
):
    # задание 3 Проверка прав доступа (только преподаватель)
    if current_user["role"] != "Teacher":
        raise HTTPException(status_code=403, detail="Permission denied")
    
    # задание 2 CRUD создание записи
    new_grade = models.Grade(**grade.model_dump())
    db.add(new_grade)
    db.commit()
    db.refresh(new_grade)
    
    # реализация требования 5 из ЛР1 автоматическое логирование
    log_entry = models.AuditLog(user_id=1, action=f"Created grade for student {grade.student_id}")
    db.add(log_entry)
    db.commit()
    
    return new_grade

@app.get("/grades/{student_id}")
def read_grades(student_id: int, db: Session = Depends(database.get_db)):
    # задание 2 CRUD чтение данных
    return db.query(models.Grade).filter(models.Grade.student_id == student_id).all()

@app.patch("/grades/{grade_id}", response_model=schemas.GradeResponse)
def update_grade(
    grade_id: int, 
    grade_update: schemas.GradeUpdate, 
    db: Session = Depends(database.get_db),
    current_user: dict = Depends(auth.get_current_user)
):
    # только преподаватель может менять оценки
    if current_user["role"] != "Teacher":
        raise HTTPException(status_code=403, detail="Permission denied")
    
    # поиск существующей записи
    db_grade = db.query(models.Grade).filter(models.Grade.id == grade_id).first()
    if not db_grade:
        raise HTTPException(status_code=404, detail="Grade not found")
    
    # обновление полей, если они переданы в запросе
    update_data = grade_update.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_grade, key, value)
    
    # сохранение изменений
    db.commit()
    db.refresh(db_grade)
    
    # логирование обновления
    log_entry = models.AuditLog(user_id=1, action=f"Updated grade ID {grade_id}")
    db.add(log_entry)
    db.commit()
    
    return db_grade

@app.delete("/grades/{grade_id}")
def delete_grade(
    grade_id: int, 
    db: Session = Depends(database.get_db),
    current_user: dict = Depends(auth.get_current_user)
):
    # проверка прав доступа: только преподаватель или админ может удалять оценки
    if current_user["role"] not in ["Teacher", "Admin"]:
        raise HTTPException(status_code=403, detail="Permission denied")
    
    # поиск записи
    db_grade = db.query(models.Grade).filter(models.Grade.id == grade_id).first()
    if not db_grade:
        raise HTTPException(status_code=404, detail="Grade not found")
    
    # удаление записи
    db.delete(db_grade)
    db.commit()
    
    # логирование удаления
    log_entry = models.AuditLog(user_id=1, action=f"Deleted grade ID {grade_id}")
    db.add(log_entry)
    db.commit()
    
    return {"detail": "Grade deleted successfully"}
