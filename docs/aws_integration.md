# Provider configuration

Seed and verify locally first. Make a private root .env from .env.aws.example. Set AWS_REGION and LLM_MODEL_ID to a model or inference profile approved for Converse tool use in that region. Classification sends positioned text and up to BEDROCK_VISUAL_PAGES preview images. Choose a model that accepts image input or set that value to zero. Extraction sends source lines and positions. Address normalization receives extracted components. Each agent requests a named structured tool result, checks JSON Schema and Pydantic, then returns data to the application.

Point S3_BUCKET_NAME at an existing bucket. Use an existing AWS profile or the SDK credential chain. Permissions needed by the adapters are Bedrock InvokeModel and bucket-scoped S3 PutObject/GetObject. Local app authorization and AWS credentials are independent. No provisioning commands are part of setup. Keep access keys outside repository files. [Boto3 credential resolution](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)

Restart FastAPI after changing environment variables. Existing filesystem documents remain accessible through their stored provider references. Keep the local storage root or original S3 bucket available when reading historical records. Configure price inputs from your own model agreement to generate estimates. Requests use bounded SDK timeouts/retries, followed by bounded agent retries. Credentials, service, tool incompatibility and structured-output failures produce an actionable processing error. A reviewer or scoped manager can retry after configuration is restored.

The AWS contract tests mock the SDK. Live acceptance requires your region, approved model, credentials and bucket. Amazon Textract is unnecessary for this PoC. Local OCR can be enabled independently of either AWS provider.

