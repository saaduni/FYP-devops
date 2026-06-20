import { Star } from "lucide-react";

const testimonials = [
  {
    quote: "InfroAI cut our deployment time from hours to minutes. The AI understands exactly what we need and sets everything up perfectly.",
    author: "Sarah Chen",
    role: "CTO at TechFlow",
    avatar: "SC"
  },
  {
    quote: "We migrated 50+ microservices to Kubernetes in a week. The AI handled all the complexity - networking, scaling, secrets. Incredible.",
    author: "Marcus Rodriguez", 
    role: "Lead DevOps at ScaleUp",
    avatar: "MR"
  },
  {
    quote: "Finally, DevOps that developers actually love. No more YAML hell. Just describe what you want and it happens.",
    author: "Emily Watson",
    role: "Engineering Manager at Rapid",
    avatar: "EW"
  }
];

const Testimonials = () => {
  return (
    <section id="testimonials" className="py-24 relative">
      <div className="container mx-auto px-6">
        <div className="text-center max-w-3xl mx-auto mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-6 text-[var(--text-primary)]">
            Loved by engineers
          </h2>
          <p className="text-lg text-muted-foreground">
            Join thousands of teams shipping faster with AI-powered DevOps.
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-8">
          {testimonials.map((testimonial, index) => (
            <div 
              key={index} 
              className="p-8 rounded-2xl border border-border bg-card hover:border-primary/30 transition-colors"
            >
              {/* Stars */}
              <div className="flex gap-1 mb-4">
                {[...Array(5)].map((_, i) => (
                  <Star key={i} className="w-5 h-5 fill-primary text-primary" />
                ))}
              </div>
              
              <p className="text-lg mb-6 text-foreground/90">&quot;{testimonial.quote}&quot;</p>
              
              <div className="flex items-center gap-4">
                <div className="w-12 h-12 rounded-full bg-primary/20 flex items-center justify-center text-primary font-semibold">
                  {testimonial.avatar}
                </div>
                <div>
                  <p className="font-semibold">{testimonial.author}</p>
                  <p className="text-sm text-muted-foreground">{testimonial.role}</p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

export default Testimonials;
