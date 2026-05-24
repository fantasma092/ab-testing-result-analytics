from datetime import UTC, datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text

from app.database import Base


class Experiment(Base):
    __tablename__ = "experiments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    metric_name = Column(String, nullable=True)
    group_column = Column(String, nullable=True)
    control_label = Column(String, default="control")
    treatment_label = Column(String, default="treatment")
    input_mode = Column(String, default="csv")  # "csv" or "manual"
    data_json = Column(Text, nullable=True)
    file_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False)
    test_name = Column(String, nullable=False)
    p_value = Column(Float, nullable=True)
    effect_size = Column(Float, nullable=True)
    power = Column(Float, nullable=True)
    ci_lower = Column(Float, nullable=True)
    ci_upper = Column(Float, nullable=True)
    is_significant = Column(Boolean, nullable=True)
    alpha = Column(Float, default=0.05)
    details_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))
