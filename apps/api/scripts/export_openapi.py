"""Print the API schema. The web client's types are generated from it (`make types`)."""

import json

from companion.core.config import Settings
from companion.main import create_app

print(json.dumps(create_app(Settings(environment="development")).openapi(), indent=2))
