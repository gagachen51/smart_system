"""SQLAlchemy 基础类与跨数据库主键类型。"""

from sqlalchemy import BigInteger, Integer
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 模型的声明式基类。"""


# SQLite 仅对 INTEGER PRIMARY KEY 自增；其他数据库使用 BIGINT。
BigIntPK = BigInteger().with_variant(Integer, "sqlite")
