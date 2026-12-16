"""病害知识库 ORM 模型。"""
from sqlalchemy import Column, Integer, String, Text

from app.db.session import Base


class Disease(Base):
    """与 YOLO 类别一一对应的病害知识条目。"""

    __tablename__ = "t_disease"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    class_id = Column(Integer, nullable=False, unique=True, comment="YOLO类别ID")
    class_name = Column(String(80), nullable=False, comment="类别名称")
    crop_name = Column(String(50), comment="作物名称")
    disease_name = Column(String(80), comment="病害名称")
    is_healthy = Column(Integer, nullable=False, default=0, comment="是否健康叶片")
    symptom = Column(Text, comment="症状描述")
    harm = Column(Text, comment="危害说明")
    control_plan = Column(Text, comment="防治方案")
    level = Column(String(10), default="中", comment="危害等级")
    image_path = Column(String(255), comment="示例图片路径")
