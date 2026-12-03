from io import BytesIO
from unittest.mock import Mock

import pytest

from app import agents, providers
from app.agents import BedrockLLMProvider, Classifier
from app.providers import S3StorageProvider, ServiceError


def test_s3(monkeypatch):
    client = Mock()
    monkeypatch.setattr(providers, "aws", lambda name: client)
    s3 = S3StorageProvider()
    s3.put("intake/test.pdf", b"pdf")
    client.put_object.assert_called_once()
    client.get_object.return_value = {"Body": BytesIO(b"pdf")}
    assert s3.get("intake/test.pdf") == b"pdf"
    client.get_object.side_effect = RuntimeError()
    with pytest.raises(ServiceError, match="GetObject"):
        s3.get("test")


def test_bedrock_structured_and_failure(monkeypatch):
    client = Mock()
    monkeypatch.setattr(agents, "aws", lambda name: client)
    client.converse.return_value = {
        "output": {
            "message": {
                "content": [
                    {
                        "toolUse": {
                            "name": "record_result",
                            "input": {
                                "certificate_type": "FSSAI",
                                "confidence": 0.9,
                                "rationale": "FSSAI licence heading",
                            },
                        }
                    }
                ]
            }
        },
        "usage": {"inputTokens": 20, "outputTokens": 12},
    }
    agent = Classifier(BedrockLLMProvider())
    assert agent.run([])["certificate_type"] == "FSSAI"
    assert (
        client.converse.call_args.kwargs["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"]["json"][
            "additionalProperties"
        ]
        is False
    )
    client.converse.side_effect = RuntimeError()
    with pytest.raises(ServiceError, match="Bedrock"):
        agent.run([])
