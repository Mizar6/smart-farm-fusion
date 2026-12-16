"""模型类别 → 知识行的别名映射表（t_disease_alias）。"""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, UniqueConstraint

from app.db.session import Base


class DiseaseAlias(Base):
    """一个模型的某一类别，对应库表里的哪一行。

    身份 = (model_key, model_class_id)：换模型后类别顺序、名字都可能变，
    只有这条映射是稳定的。
    """

    __tablename__ = "t_disease_alias"
    __table_args__ = (UniqueConstraint("model_key", "model_class_id", name="uq_alias_model_class"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    model_key = Column(String(12), nullable=False, index=True, comment="权重指纹 sha256[:12]")
    model_class_id = Column(Integer, nullable=False, comment="模型内的类别编号")
    model_name = Column(String(120), comment="建立映射时的类名（留档）")
    disease_id = Column(Integer, nullable=True, comment="对应 t_disease.id，NULL 表示明确未映射")
    confirmed = Column(Integer, nullable=False, default=0, comment="0 自动 / 1 人工确认")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
