from sqlalchemy import Column, Integer, String, DateTime, Boolean, Float, ForeignKey, Text, Date, BigInteger, Time
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String(100))
    first_name = Column(String(100))
    last_name = Column(String(100))
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    time_records = relationship("TimeRecord", back_populates="user")
    finance_reports = relationship("FinanceReport", back_populates="user")
    tasks = relationship("Task", back_populates="user")


class TimeRecord(Base):
    __tablename__ = 'time_records'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'))
    date = Column(Date, default=datetime.utcnow().date)
    
    # ИСПРАВЛЕНО: Time вместо DateTime
    start_time = Column(Time)
    end_time = Column(Time)
    break_start = Column(Time)
    break_end = Column(Time)
    
    status = Column(String(20))

    user = relationship("User", back_populates="time_records")


class FinanceReport(Base):
    __tablename__ = 'finance_reports'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'))
    date = Column(Date, default=datetime.utcnow().date)
    start_balance = Column(Float, nullable=False)
    revenue = Column(Float, nullable=False)
    expenses = Column(Float, nullable=False)
    notes = Column(Text)
    submitted_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="finance_reports")


class Task(Base):
    __tablename__ = 'tasks'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'))
    title = Column(String(200), nullable=False)
    description = Column(Text)
    task_type = Column(String(20))
    status = Column(String(20), default='pending')
    due_date = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(BigInteger)

    # Добавленные поля
    is_recurring = Column(Boolean, default=False)
    recurrence_pattern = Column(String(50))
    recurrence_days = Column(String(100))
    reminder_time = Column(DateTime)
    next_reminder = Column(DateTime)

    user = relationship("User", back_populates="tasks")


class WorkSchedule(Base):
    __tablename__ = 'work_schedules'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'))
    date = Column(Date, nullable=False)
    day_type = Column(String(20))
    start_time = Column(DateTime)
    end_time = Column(DateTime)

    user = relationship("User")