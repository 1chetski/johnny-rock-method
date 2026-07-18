"use client"

import { useState } from "react"
import Image from "next/image"
import { Play, Clock, Flame, Users } from "lucide-react"

const classes = [
  {
    id: "01",
    title: "Pilates Flow",
    description: "Reformer-inspired strength, posture, core control, and long elegant movement.",
    image: "https://images.unsplash.com/photo-1518611012118-696072aa579a?q=80&w=800&auto=format&fit=crop",
    duration: "45 min",
    intensity: "Medium",
    level: "All Levels",
  },
  {
    id: "02",
    title: "Rebounder Cardio",
    description: "Low-impact cardio for energy, coordination, lymphatic flow, and joint-friendly conditioning.",
    image: "https://images.unsplash.com/photo-1571019614242-c5c5dee9f50b?q=80&w=800&auto=format&fit=crop",
    duration: "30 min",
    intensity: "High",
    level: "Beginner+",
  },
  {
    id: "03",
    title: "Kettlebell Strength",
    description: "Functional power for hips, shoulders, posture, balance, and everyday strength.",
    image: "https://images.unsplash.com/photo-1517963879433-6ad2b056d712?q=80&w=800&auto=format&fit=crop",
    duration: "40 min",
    intensity: "High",
    level: "Intermediate",
  },
  {
    id: "04",
    title: "Mobility Rituals",
    description: "Recovery-based movement to restore range, ease tension, and keep the body feeling young.",
    image: "https://images.unsplash.com/photo-1544367567-0f2fcb009e0b?q=80&w=800&auto=format&fit=crop",
    duration: "25 min",
    intensity: "Low",
    level: "All Levels",
  },
]

export function ClassesSection() {
  const [hoveredClass, setHoveredClass] = useState<string | null>(null)

  return (
    <section id="classes" className="relative py-24 md:py-32 px-6">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center gap-5 mb-6">
          <div className="w-20 h-px bg-primary" />
          <span className="font-sans text-xs uppercase tracking-[0.28em] text-accent">
            Class Library
          </span>
        </div>

        <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-6 mb-16">
          <h2 className="text-4xl md:text-5xl lg:text-6xl font-light tracking-[-0.04em] text-accent font-serif text-balance max-w-2xl">
            Four pillars of intelligent movement
          </h2>
          <p className="font-sans text-base text-foreground max-w-md leading-7">
            Each class is designed with purpose, progressing through precise movements that build strength, control, and longevity.
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-6">
          {classes.map((classItem) => (
            <div
              key={classItem.id}
              className="group relative border border-primary/25 rounded-3xl overflow-hidden bg-white/10 backdrop-blur-sm hover:bg-white/20 transition-all duration-300"
              onMouseEnter={() => setHoveredClass(classItem.id)}
              onMouseLeave={() => setHoveredClass(null)}
            >
              <div className="flex flex-col sm:flex-row">
                <div className="relative w-full sm:w-48 h-48 sm:h-auto shrink-0">
                  <Image
                    src={classItem.image}
                    alt={classItem.title}
                    fill
                    className="object-cover"
                  />
                  <div 
                    className={`absolute inset-0 bg-black/40 flex items-center justify-center transition-opacity duration-300 ${
                      hoveredClass === classItem.id ? "opacity-100" : "opacity-0"
                    }`}
                  >
                    <div className="w-14 h-14 rounded-full bg-primary flex items-center justify-center">
                      <Play className="w-6 h-6 text-white fill-white ml-1" />
                    </div>
                  </div>
                </div>

                <div className="flex-1 p-6 sm:p-8">
                  <div className="flex items-start justify-between mb-4">
                    <span className="font-sans text-xs text-primary/60">{classItem.id}</span>
                    <div className="flex gap-4 font-sans text-xs text-foreground/70">
                      <span className="flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5" />
                        {classItem.duration}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <Flame className="w-3.5 h-3.5" />
                        {classItem.intensity}
                      </span>
                    </div>
                  </div>

                  <h3 className="text-2xl font-serif text-accent mb-3 group-hover:text-primary transition-colors">
                    {classItem.title}
                  </h3>

                  <p className="font-sans text-sm text-foreground leading-6 mb-4">
                    {classItem.description}
                  </p>

                  <div className="flex items-center gap-2 font-sans text-xs text-foreground/60">
                    <Users className="w-3.5 h-3.5" />
                    {classItem.level}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-12 text-center">
          <a 
            href="#membership"
            className="inline-flex items-center gap-2 font-sans text-sm text-accent hover:text-primary transition-colors group"
          >
            View all 50+ classes
            <span className="group-hover:translate-x-1 transition-transform">&rarr;</span>
          </a>
        </div>
      </div>
    </section>
  )
}
