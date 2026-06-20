"use client";

import { ArrowRight, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import TerminalDemo from "./TerminalDemo";
import Link from "next/link";

const Hero = () => {
  return (
    <section className="relative min-h-screen flex items-center justify-center overflow-hidden pt-20">
      {/* Background glow effect */}
      <div className="hero-glow" />
      
      {/* Grid background */}
      <div className="absolute inset-0 grid-bg opacity-30" />
      
      <div className="container mx-auto px-6 relative z-10">
        <div className="max-w-5xl mx-auto text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full border border-border bg-card/50 backdrop-blur-sm mb-8 animate-fade-in">
            <span className="w-2 h-2 rounded-full bg-accent animate-pulse" />
            <span className="text-sm text-muted-foreground">Now with GPT-4o integration</span>
          </div>

          {/* Headline */}
          <h1 className="text-4xl md:text-6xl lg:text-7xl font-bold tracking-tight mb-6 animate-fade-in" style={{ animationDelay: '0.1s' }}>
            Deploy Infrastructure
            <br />
            <span className="gradient-text">With AI Agents</span>
          </h1>

          {/* Subheadline */}
          <p className="text-lg md:text-xl text-muted-foreground max-w-2xl mx-auto mb-10 animate-fade-in" style={{ animationDelay: '0.2s' }}>
            Stop writing YAML. Let AI understand your intent and deploy your infrastructure automatically. 
            From Kubernetes to serverless, we handle the complexity.
          </p>

          {/* CTA Buttons */}
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 mb-16 animate-fade-in" style={{ animationDelay: '0.3s' }}>
            <Link href="/register">
              <Button className="btn-primary text-base px-8 py-6 h-auto group">
                Start Deploying Free
                <ArrowRight className="ml-2 w-4 h-4 group-hover:translate-x-1 transition-transform" />
              </Button>
            </Link>
            <Button variant="secondary" className="btn-secondary text-base px-8 py-6 h-auto group">
              <Play className="mr-2 w-4 h-4" />
              Watch Demo
            </Button>
          </div>

          {/* Terminal Demo */}
          <div className="animate-fade-in" style={{ animationDelay: '0.4s' }}>
            <TerminalDemo />
          </div>

          {/* Social proof */}
          
        </div>
      </div>
    </section>
  );
};

export default Hero;
