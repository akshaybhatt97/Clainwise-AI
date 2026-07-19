from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Union

from pydantic import BaseModel, ConfigDict


class ORMBaseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


JSONValue = Union[dict[str, Any], List[Any]]
DateType = date
DateTimeType = datetime
AmountType = Decimal
