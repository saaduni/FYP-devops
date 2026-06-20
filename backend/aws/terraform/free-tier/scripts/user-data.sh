```bash
#!/bin/bash
set -e

# Log everything
exec > >(tee /var/log/user-data.log)
exec 2>&1

echo "Starting DevOps AI Backend setup..."

# Update system
yum update -y

# Install basic tools
yum install -y git wget unzip nginx

# Install Python 3.12
yum install -y python3.12 python3.12-pip

# Install Docker
yum install -y docker
systemctl start docker
systemctl enable docker
usermod -a -G docker ec2-user

# Install AWS CLI v2
cd /tmp
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
./aws/install
rm -rf aws awscliv2.zip

# Install Terraform
cd /tmp
wget https://releases.hashicorp.com/terraform/1.7.0/terraform_1.7.0_linux_amd64.zip
unzip terraform_1.7.0_linux_amd64.zip
mv terraform /usr/local/bin/
rm terraform_1.7.0_linux_amd64.zip

# Configure Nginx
cat > /etc/nginx/conf.d/backend.conf <<'EOF'
server {
    listen 80;
    server_name _;
    
    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /health {
        proxy_pass http://localhost:8000/health;
    }
}
EOF

# Start Nginx
systemctl start nginx
systemctl enable nginx

# Create application directory
mkdir -p /home/ec2-user/devops-ai-agent
chown -R ec2-user:ec2-user /home/ec2-user/devops-ai-agent

# Create systemd service for backend
cat > /etc/systemd/system/devops-ai-backend.service <<'EOF'
[Unit]
Description=DevOps AI Backend Service
After=network.target

[Service]
Type=simple
User=ec2-user
WorkingDirectory=/home/ec2-user/devops-ai-agent/backend
Environment="PATH=/home/ec2-user/devops-ai-agent/backend/.venv/bin"
ExecStart=/home/ec2-user/devops-ai-agent/backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload

# Create setup completion marker
echo "Setup completed at $(date)" > /home/ec2-user/setup-complete.txt
chown ec2-user:ec2-user /home/ec2-user/setup-complete.txt

echo "DevOps AI Backend setup complete!"
```
