# Configuration loader template for Fabric notebooks.
# This is an OPTIONAL source template, not deployed or run by default.
# Pass a non-secret config JSON string from a pipeline parameter or read a controlled
# JSON file in OneLake. Do not store passwords, client secrets or tokens in JSON.
import json
from dataclasses import dataclass

@dataclass(frozen=True)
class JobConfig:
    client: str
    environment: str
    source_name: str
    source_path: str
    target_path: str
    primary_key: str
    watermark_column: str
    batch_size: int = 10000

    @classmethod
    def from_mapping(cls, data):
        required = ('client', 'environment', 'source_name', 'source_path',
                    'target_path', 'primary_key', 'watermark_column')
        missing = [name for name in required if not isinstance(data.get(name), str) or not data[name].strip()]
        if missing:
            raise ValueError('Missing/empty configuration: ' + ', '.join(missing))
        if data['environment'] not in ('dev', 'test', 'prod'):
            raise ValueError('Invalid environment')
        for name in ('primary_key', 'watermark_column'):
            if not data[name].isidentifier():
                raise ValueError(f'Invalid column identifier: {name}')
        size = data.get('batch_size', 10000)
        if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= 1000000:
            raise ValueError('batch_size must be between 1 and 1,000,000')
        return cls(**{name: data[name] for name in required}, batch_size=size)


def load_config_json(text):
    # Pipeline notebook parameter: JSON string. Reject unknown keys to catch typos.
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object')
    allowed = set(JobConfig.__dataclass_fields__)
    extra = set(data) - allowed
    if extra:
        raise ValueError('Unexpected configuration fields: ' + ', '.join(sorted(extra)))
    return JobConfig.from_mapping(data)


def load_config_onelake(path):
    # Requires read access to the OneLake path; never read an untrusted path.
    # notebookutils is available inside Fabric notebooks.
    text = notebookutils.fs.head(path, 1024 * 1024)
    return load_config_json(text)

# Example usage (uncomment after setting your own values):
# config = load_config_json('{"client":"contoso","environment":"dev",'
#     '"source_name":"sales","source_path":"Files/raw/sales",'
#     '"target_path":"Tables/bronze_sales","primary_key":"order_id",'
#     '"watermark_column":"modified_at"}')
# print(config.source_name, config.environment)
