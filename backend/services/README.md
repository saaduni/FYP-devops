# LLM Service

The LLM Service provides natural language processing capabilities for the DevOps AI Agent platform using Claude (Anthropic), ChatGPT (OpenAI), and OpenRouter APIs.

## Features

- **Multi-LLM Support**: Supports Claude, ChatGPT, and OpenRouter APIs with configurable default provider
- **Intent Recognition**: Parses natural language commands into structured Intent objects
- **Deployment Specification Generation**: Creates complete AWS deployment specifications from intents
- **Template Generation**: Generates CloudFormation and Terraform templates
- **Response Caching**: Optional Redis-based caching with configurable TTL (1 hour default)
- **Multi-turn Conversations**: Maintains context across multiple interactions

## Configuration

Set the following environment variables:

```bash
# Optional: At least one API key should be provided
ANTHROPIC_API_KEY=your-anthropic-api-key-here
OPENAI_API_KEY=your-openai-api-key-here
OPENROUTER_API_KEY=your-openrouter-api-key-here

# Optional: Default provider (defaults to "openrouter")
DEFAULT_LLM_PROVIDER=openrouter  # or "claude" or "openai"
```

## Usage

### Basic Usage

```python
from backend.services import LLMService

# Initialize service (uses OpenRouter by default)
llm_service = LLMService()

# Process a natural language command
intent = await llm_service.process_command(
    command="Deploy a Node.js app with PostgreSQL database to AWS",
    context=None  # Optional conversation context
)

print(f"App Type: {intent.app_type}")
print(f"Target Services: {intent.target_services}")
print(f"Configuration: {intent.configuration}")
```

### With Specific Provider

```python
# Use OpenRouter (default)
llm_service = LLMService(default_provider="openrouter")

# Use Claude
llm_service = LLMService(default_provider="claude")

# Use ChatGPT
llm_service = LLMService(default_provider="openai")
```

### With Custom OpenRouter Model

```python
# Use a different OpenRouter model
llm_service = LLMService(
    default_provider="openrouter",
    openrouter_model="anthropic/claude-3.5-sonnet"
)
```

### With Caching

```python
from backend.services import LLMService
# Assuming you have a Redis cache service
from your_cache_module import RedisCacheService

cache_service = RedisCacheService()
await cache_service.connect()

llm_service = LLMService(cache_service=cache_service)

# Subsequent identical requests will use cached responses
intent = await llm_service.process_command("Deploy a Python app")
```

### Generate Deployment Specification

```python
# After getting an intent
spec = await llm_service.generate_deployment_spec(intent)

print(f"Resources: {spec.resources}")
print(f"Security Config: {spec.security_config}")
print(f"Estimated Cost: ${spec.estimated_cost}")
```

### Generate Infrastructure Templates

```python
# Generate CloudFormation template
cf_template = await llm_service.generate_template(spec, format="cloudformation")
print(cf_template)

# Generate Terraform template
tf_template = await llm_service.generate_template(spec, format="terraform")
print(tf_template)
```

### Multi-turn Conversations

```python
# First interaction
intent1 = await llm_service.process_command(
    command="I want to deploy a web app",
    context=None
)

# If clarification is needed
if intent1.is_ambiguous:
    print(f"Clarification needed: {intent1.clarification_needed}")
    
    # Second interaction with context
    context = [
        {"role": "user", "content": "I want to deploy a web app"},
        {"role": "assistant", "content": intent1.clarification_needed},
        {"role": "user", "content": "It's a Node.js application"}
    ]
    
    intent2 = await llm_service.process_command(
        command="It's a Node.js application",
        context=context
    )
```

## API Reference

### LLMService

#### `__init__(anthropic_api_key, openai_api_key, openrouter_api_key, cache_service, default_provider, openrouter_model)`

Initialize the LLM Service.

**Parameters:**
- `anthropic_api_key` (str, optional): Anthropic API key (defaults to env var)
- `openai_api_key` (str, optional): OpenAI API key (defaults to env var)
- `openrouter_api_key` (str, optional): OpenRouter API key (defaults to env var or hardcoded default)
- `cache_service` (optional): Redis cache service instance
- `default_provider` (str): Default LLM provider ("claude", "openai", or "openrouter")
- `openrouter_model` (str): Model to use with OpenRouter (default: "xiaomi/mimo-v2-flash")

#### `async process_command(command, context) -> Intent`

Parse natural language command and extract structured intent.

**Parameters:**
- `command` (str): User's natural language deployment command
- `context` (List[Dict], optional): Previous conversation messages

**Returns:**
- `Intent`: Structured intent object

**Raises:**
- `ValueError`: If LLM fails to process command

#### `async generate_deployment_spec(intent) -> DeploymentSpecification`

Generate complete deployment specification from intent.

**Parameters:**
- `intent` (Intent): Parsed intent from user command

**Returns:**
- `DeploymentSpecification`: Complete deployment specification

**Raises:**
- `ValueError`: If LLM fails to generate specification

#### `async generate_template(spec, format) -> str`

Generate IaC template from deployment specification.

**Parameters:**
- `spec` (DeploymentSpecification): Complete deployment specification
- `format` (str): Template format ("cloudformation" or "terraform")

**Returns:**
- `str`: Valid CloudFormation YAML or Terraform HCL string

**Raises:**
- `ValueError`: If format is invalid or LLM fails to generate template

## Error Handling

The service raises `ValueError` exceptions with descriptive messages when:
- API keys are not configured
- LLM fails to process requests
- Invalid template format is specified
- JSON parsing fails

Example error handling:

```python
try:
    intent = await llm_service.process_command(command)
except ValueError as e:
    print(f"Error: {e}")
    # Provide user-friendly error message and suggestions
```

## Response Caching

When a cache service is provided, LLM responses are cached with:
- **Cache Key**: SHA-256 hash of the prompt
- **TTL**: 1 hour (3600 seconds)
- **Scope**: Identical prompts return cached responses

This significantly reduces API costs and improves response times for repeated queries.

## Supported Application Types

- `nodejs`: Node.js applications
- `python`: Python applications
- `java`: Java applications
- `docker`: Dockerized applications
- `static`: Static websites
- `serverless`: Serverless functions (Lambda)

## Supported AWS Services

The service can recognize and configure:
- EC2 (Elastic Compute Cloud)
- RDS (Relational Database Service)
- S3 (Simple Storage Service)
- Lambda (Serverless Functions)
- VPC (Virtual Private Cloud)
- Security Groups
- IAM Roles
- CloudWatch (Monitoring)
- And more...

## Best Practices

1. **Always provide context** for multi-turn conversations to maintain coherent interactions
2. **Handle ambiguous intents** by checking `intent.is_ambiguous` and requesting clarification
3. **Use caching** in production to reduce API costs and improve performance
4. **Set appropriate timeouts** when calling LLM APIs to handle slow responses
5. **Validate generated specifications** before provisioning AWS resources
6. **Log LLM interactions** for debugging and audit purposes

## Testing

See the test files in `backend/tests/unit/test_llm_service.py` for comprehensive examples.

## Requirements

- Python 3.12+
- anthropic>=0.18.0
- openai>=1.12.0
- Redis (optional, for caching)

## License

Part of the DevOps AI Agent platform.
