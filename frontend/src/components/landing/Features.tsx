import { 
  Zap, 
  Shield, 
  GitBranch, 
  LineChart, 
  Globe, 
  Cpu,
  Lock,
  RefreshCw,
  Terminal
} from "lucide-react";

const features = [
  {
    icon: Zap,
    title: "Instant Deployments",
    description: "Push to deploy in seconds. Our AI optimizes build times and caches dependencies intelligently."
  },
  {
    icon: Shield,
    title: "Security First",
    description: "Automatic vulnerability scanning, secrets management, and compliance monitoring built-in."
  },
  {
    icon: GitBranch,
    title: "GitOps Native",
    description: "Every deployment is tracked. Rollback to any commit instantly with full audit trails."
  },
  {
    icon: LineChart,
    title: "Smart Scaling",
    description: "AI-powered auto-scaling that predicts traffic patterns and scales before you need it."
  },
  {
    icon: Globe,
    title: "Edge Deployment",
    description: "Deploy to 200+ edge locations worldwide. Your users get sub-50ms latency everywhere."
  },
  {
    icon: Cpu,
    title: "AI Infrastructure",
    description: "Run LLMs, vector databases, and ML workloads with GPU support and optimized runtimes."
  },
  {
    icon: Lock,
    title: "Zero-Trust Network",
    description: "Service mesh, mTLS, and network policies configured automatically by our AI agents."
  },
  {
    icon: RefreshCw,
    title: "Self-Healing",
    description: "Automatic failure detection and recovery. Your services stay up even when things break."
  },
  {
    icon: Terminal,
    title: "Natural Language",
    description: "Describe what you want in plain English. Our AI translates intent into infrastructure."
  }
];

const Features = () => {
  return (
    <section id="features" className="py-24 relative">
      <div className="container mx-auto px-6">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-6">
            Everything you need to
            <span className="text-[var(--text-primary)]"> ship faster</span>
          </h2>
          <p className="text-lg text-muted-foreground">
            Stop managing infrastructure. Start building products. Our AI agents handle the complexity so you can focus on what matters.
          </p>
        </div>

        <div className="feature-grid">
          {features.map((feature, index) => (
            <div 
              key={index} 
              className="feature-card group"
              style={{ animationDelay: `${index * 0.1}s` }}
            >
              <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4 group-hover:bg-primary/20 transition-colors">
                <feature.icon className="w-6 h-6 text-primary" />
              </div>
              <h3 className="text-xl font-semibold mb-2">{feature.title}</h3>
              <p className="text-muted-foreground">{feature.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

export default Features;
