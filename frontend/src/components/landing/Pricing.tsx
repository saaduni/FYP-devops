"use client";

import { Check, Zap, Server, Database, HardDrive, Globe, Activity } from "lucide-react";
import { Button } from "@/components/ui/button";
import Link from "next/link";
import { useState } from "react";

const resourcePricing = [
  {
    icon: Server,
    name: "Compute (EC2)",
    items: [
      { name: "t3.micro (1 vCPU, 1GB)", price: "$0.015/hr", monthly: "~$11/mo" },
      { name: "t3.small (2 vCPU, 2GB)", price: "$0.03/hr", monthly: "~$22/mo" },
      { name: "t3.medium (2 vCPU, 4GB)", price: "$0.06/hr", monthly: "~$44/mo" },
    ]
  },
  {
    icon: Database,
    name: "Database (RDS)",
    items: [
      { name: "db.t3.micro (1 vCPU, 1GB)", price: "$0.025/hr", monthly: "~$18/mo" },
      { name: "db.t3.small (2 vCPU, 2GB)", price: "$0.05/hr", monthly: "~$37/mo" },
      { name: "Storage", price: "$0.15/GB/mo", monthly: "" },
    ]
  },
  {
    icon: HardDrive,
    name: "Storage",
    items: [
      { name: "S3 Standard", price: "$0.03/GB/mo", monthly: "" },
      { name: "EBS gp3", price: "$0.10/GB/mo", monthly: "" },
      { name: "Container Registry (ECR)", price: "$0.13/GB/mo", monthly: "" },
    ]
  },
  {
    icon: Globe,
    name: "Networking",
    items: [
      { name: "Load Balancer (ALB)", price: "$0.03/hr", monthly: "~$22/mo" },
      { name: "Data Transfer Out", price: "$0.12/GB", monthly: "" },
      { name: "Custom Domain (Route53)", price: "$0.75/zone/mo", monthly: "" },
    ]
  },
  {
    icon: Activity,
    name: "Monitoring",
    items: [
      { name: "CloudWatch Logs", price: "$0.65/GB ingested", monthly: "" },
      { name: "Custom Metrics", price: "$0.40/metric/mo", monthly: "" },
      { name: "Alarms", price: "$0.15/alarm/mo", monthly: "" },
    ]
  },
];

const exampleStacks = [
  {
    name: "Hobby Project",
    description: "Personal projects, learning, small apps",
    resources: [
      "1x t3.micro instance",
      "1x db.t3.micro database",
      "5GB S3 storage",
      "Custom domain + SSL",
    ],
    estimate: "$15-35",
    popular: false
  },
  {
    name: "Production App",
    description: "Startups, small businesses, production workloads",
    resources: [
      "1x t3.small instance",
      "1x db.t3.small database",
      "1x Load Balancer",
      "20GB storage",
      "Auto-scaling enabled",
      "Monitoring & alerts",
    ],
    estimate: "$80-120",
    popular: true
  },
  {
    name: "High Traffic",
    description: "Growing businesses, high-traffic applications",
    resources: [
      "2x t3.medium instances",
      "1x db.t3.medium (Multi-AZ)",
      "1x Load Balancer",
      "100GB storage",
      "CDN distribution",
      "Advanced monitoring",
    ],
    estimate: "$200-400",
    popular: false
  }
];

const Pricing = () => {
  const [showDetails, setShowDetails] = useState(false);

  return (
    <section id="pricing" className="py-24 relative bg-card/30">
      <div className="container mx-auto px-6">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-6 text-[var(--text-primary)]">
            Simple pay-as-you-go pricing
          </h2>
          <p className="text-lg text-muted-foreground mb-4">
            No subscriptions. No hidden fees. Pay only for the resources you use.
          </p>
          <p className="text-sm text-muted-foreground">
            AWS power, Railway simplicity. We handle the complexity, you pay for what you consume.
          </p>
        </div>

        {/* Example Stacks */}
        <div className="grid md:grid-cols-3 gap-8 max-w-6xl mx-auto mb-16">
          {exampleStacks.map((stack, index) => (
            <div 
              key={index} 
              className={`relative p-8 rounded-2xl border ${
                stack.popular 
                  ? 'border-primary bg-card shadow-lg shadow-primary/10' 
                  : 'border-border bg-card/50'
              }`}
            >
              {stack.popular && (
                <div className="absolute -top-3 left-1/2 -translate-x-1/2">
                  <span className="px-4 py-1 rounded-full bg-primary text-primary-foreground text-sm font-medium">
                    Most Common
                  </span>
                </div>
              )}
              
              <div className="mb-6">
                <h3 className="text-xl font-semibold mb-2">{stack.name}</h3>
                <div className="flex items-baseline gap-1">
                  <span className="text-4xl font-bold">{stack.estimate}</span>
                  <span className="text-muted-foreground">/month</span>
                </div>
                <p className="text-muted-foreground mt-2">{stack.description}</p>
              </div>

              <ul className="space-y-3 mb-8">
                {stack.resources.map((resource, i) => (
                  <li key={i} className="flex items-center gap-3">
                    <Check className="w-5 h-5 text-accent flex-shrink-0" />
                    <span className="text-muted-foreground">{resource}</span>
                  </li>
                ))}
              </ul>

              <Link href="/register">
                <Button 
                  className={`w-full py-6 h-auto ${
                    stack.popular ? 'btn-primary' : 'btn-secondary'
                  }`}
                >
                  Start Building
                </Button>
              </Link>
            </div>
          ))}
        </div>

        {/* Toggle for detailed pricing */}
        <div className="text-center mb-8">
          <Button 
            variant="secondary" 
            onClick={() => setShowDetails(!showDetails)}
            className="btn-secondary"
          >
            {showDetails ? "Hide" : "Show"} Detailed Resource Pricing
          </Button>
        </div>

        {/* Detailed Resource Pricing */}
        {showDetails && (
          <div className="max-w-6xl mx-auto">
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
              {resourcePricing.map((category, index) => (
                <div key={index} className="p-6 rounded-xl border border-border bg-card">
                  <div className="flex items-center gap-3 mb-4">
                    <div className="w-10 h-10 rounded-lg bg-primary/10 flex items-center justify-center">
                      <category.icon className="w-5 h-5 text-primary" />
                    </div>
                    <h3 className="font-semibold">{category.name}</h3>
                  </div>
                  <div className="space-y-3">
                    {category.items.map((item, i) => (
                      <div key={i} className="flex justify-between items-start text-sm">
                        <span className="text-muted-foreground">{item.name}</span>
                        <div className="text-right">
                          <span className="font-medium">{item.price}</span>
                          {item.monthly && (
                            <span className="block text-xs text-muted-foreground">{item.monthly}</span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {/* Free tier note */}
            <div className="mt-8 p-6 rounded-xl border border-accent/30 bg-accent/5 text-center">
              <Zap className="w-8 h-8 text-accent mx-auto mb-3" />
              <h4 className="font-semibold mb-2">Free Tier Included</h4>
              <p className="text-sm text-muted-foreground max-w-2xl mx-auto">
                New users get $50 in credits to explore the platform. Plus, many AWS services include free tier usage 
                (750 hours EC2 t3.micro, 5GB S3, etc.) that we pass through to you.
              </p>
            </div>
          </div>
        )}

        {/* Value proposition */}
        <div className="mt-16 text-center">
          <p className="text-sm text-muted-foreground">
            No credit card required to start • Real-time usage dashboard • Scale up or down anytime
          </p>
        </div>
      </div>
    </section>
  );
};

export default Pricing;
