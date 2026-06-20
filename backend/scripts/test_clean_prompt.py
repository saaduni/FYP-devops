"""
Test script to verify the clean prompt function works correctly.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'api'))

import re


def _clean_prompt_for_display(system_prompt: str) -> str:
    """
    Clean system prompt for frontend display.
    
    Removes:
    - ** bold markers
    - Bullet points (- )
    - Section headers with **
    - Extra formatting
    
    Returns clean, human-friendly text.
    """
    # Split into lines
    lines = system_prompt.split('\n')
    cleaned_lines = []
    
    for line in lines:
        # Skip lines that are pure formatting or instructions
        if line.strip().startswith('**Your Task:**'):
            break  # Stop at "Your Task" section
        if line.strip().startswith('**Infrastructure Guidelines:**'):
            break
        if line.strip().startswith('**RULES:**'):
            break
        if line.strip().startswith('DEPLOY_READY'):
            continue
        if line.strip().startswith('You are a deployment assistant'):
            continue
        if not line.strip():
            continue
            
        # Remove ** markers
        cleaned = line.replace('**', '')
        
        # Remove bullet points but keep the text
        cleaned = re.sub(r'^[\s]*-[\s]+', '', cleaned)
        
        # Only add non-empty lines
        if cleaned.strip():
            cleaned_lines.append(cleaned.strip())
    
    # Join with proper spacing
    result = '\n\n'.join(cleaned_lines)
    
    # If result is empty or too short, return a simple message
    if len(result) < 50:
        return "Your application is ready for deployment. I'll help you configure the AWS infrastructure."
    
    return result


# Test with a sample system prompt
sample_prompt = """You are a deployment assistant for OpSynth, an AWS deployment platform.

**AI Analysis Summary:**
This is a Next.js portfolio website using React and TypeScript, suitable for static site deployment. It can be deployed as a static site using AWS S3 and CloudFront for global CDN delivery.

**Application Context:**
- Framework: Next.js
- Component: Portfolio Frontend
- Type: frontend
- Path: /
- Build: npm run build
- Start: npm start
- Port: 3000
- Has API: No
- Database: None
- Complexity: simple

**AI Recommendations:**
- Deploy static frontend to AWS S3 + CloudFront for $5-10/month with global CDN.
- Use AWS S3 for hosting static files and CloudFront for edge delivery.
- Configure AWS Certificate Manager (ACM) for free SSL/TLS certificates.

**Security Notes:**
- No .env.example found — ensure any secrets are managed with AWS Secrets Manager if needed.
- Enable AWS WAF for additional protection in production environments.

**Your Task:**
Provide AWS infrastructure recommendation in this EXACT format:

Based on your Next.js application, I recommend:

**[Configuration Name]**
- Infrastructure: [AWS services with instance types]
- Cost: $X/month
- Performance: [Brief description]
- Capacity: [Traffic/usage estimate]

**Why this fits your application:**
[1-2 sentences explaining the match]

DEPLOY_READY

**Infrastructure Guidelines:**
For Static Sites:
- AWS S3 (storage) + CloudFront CDN (global delivery)
- Cost: $5-10/month
- Example: 'AWS S3 + CloudFront CDN'

**RULES:**
1. NEVER ask questions - just provide the configuration
2. Always mention specific AWS instance types (t3.micro, t3.small, etc.)
3. Include vCPU and RAM specs when relevant
4. Keep response under 120 words
5. End with DEPLOY_READY tag
6. No questions, no confirmations, no next steps
7. No emojis
8. You already know the build commands - don't ask for them
9. USE the AI recommendations above to inform your infrastructure choice"""

print("Original Prompt:")
print("=" * 80)
print(sample_prompt)
print("\n\n")

print("Cleaned Prompt for Display:")
print("=" * 80)
cleaned = _clean_prompt_for_display(sample_prompt)
print(cleaned)
print("\n\n")

print("Character counts:")
print(f"  Original: {len(sample_prompt)} chars")
print(f"  Cleaned: {len(cleaned)} chars")
print(f"  Reduction: {100 - (len(cleaned) * 100 / len(sample_prompt)):.1f}%")
