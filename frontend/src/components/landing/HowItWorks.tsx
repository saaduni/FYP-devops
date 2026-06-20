import { MessageSquare, Cpu, Rocket, BarChart } from "lucide-react";

const steps = [
  {
    icon: MessageSquare,
    step: "01",
    title: "Describe Your Intent",
    description: "Tell our AI what you want to deploy in plain English. No YAML, no configuration files, no complexity."
  },
  {
    icon: Cpu,
    step: "02", 
    title: "AI Generates Infrastructure",
    description: "Our agents analyze your codebase, detect dependencies, and generate optimized infrastructure configs."
  },
  {
    icon: Rocket,
    step: "03",
    title: "One-Click Deploy",
    description: "Review the generated infrastructure and deploy with confidence. Rollback anytime if needed."
  },
  {
    icon: BarChart,
    step: "04",
    title: "Monitor & Optimize",
    description: "AI continuously monitors performance and suggests optimizations to reduce cost and improve reliability."
  }
];

const HowItWorks = () => {
  return (
    <section id="how-it-works" className="py-24 relative bg-card/30">
      <div className="container mx-auto px-6">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-6 text-[var(--text-primary)]">
            How it works
          </h2>
          <p className="text-lg text-muted-foreground">
            From idea to production in minutes, not weeks. Our AI handles the heavy lifting.
          </p>
        </div>

        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-8">
          {steps.map((step, index) => (
            <div key={index} className="relative">
              {/* Connector line */}
              {index < steps.length - 1 && (
                <div className="hidden lg:block absolute top-12 left-[60%] w-full h-px bg-gradient-to-r from-primary/50 to-transparent" />
              )}
              
              <div className="text-center">
                <div className="relative inline-flex items-center justify-center mb-6">
                  <div className="w-24 h-24 rounded-2xl bg-primary/10 flex items-center justify-center border border-primary/20">
                    <step.icon className="w-10 h-10 text-primary" />
                  </div>
                  <span className="absolute -top-2 -right-2 w-8 h-8 rounded-full bg-primary text-primary-foreground text-sm font-bold flex items-center justify-center">
                    {step.step}
                  </span>
                </div>
                <h3 className="text-xl font-semibold mb-3">{step.title}</h3>
                <p className="text-muted-foreground">{step.description}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

export default HowItWorks;
