import Image from "next/image"
import { Star } from "lucide-react"

const testimonials = [
  {
    quote: "Johnny transformed not just my body, but my entire relationship with movement. At 58, I feel stronger and more capable than I did at 40.",
    author: "Margaret H.",
    location: "Palm Beach, FL",
    image: "https://images.unsplash.com/photo-1544005313-94ddf0286df2?q=80&w=200&auto=format&fit=crop",
  },
  {
    quote: "The attention to detail in every class is remarkable. This is fitness for people who appreciate craftsmanship.",
    author: "Richard T.",
    location: "Greenwich, CT",
    image: "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?q=80&w=200&auto=format&fit=crop",
  },
  {
    quote: "After years of high-impact training that left me injured, Johnny&apos;s method rebuilt my body intelligently. No more pain, just progress.",
    author: "Catherine M.",
    location: "Aspen, CO",
    image: "https://images.unsplash.com/photo-1438761681033-6461ffad8d80?q=80&w=200&auto=format&fit=crop",
  },
]

const stats = [
  { value: "30+", label: "Years Experience" },
  { value: "10K+", label: "Students Trained" },
  { value: "50+", label: "Classes Available" },
  { value: "4.9", label: "Average Rating" },
]

export function ExperienceSection() {
  return (
    <section id="experience" className="relative py-24 md:py-32 px-6">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center gap-5 mb-6">
          <div className="w-20 h-px bg-primary" />
          <span className="font-sans text-xs uppercase tracking-[0.28em] text-accent">
            The Experience
          </span>
        </div>

        <h2 className="text-4xl md:text-5xl lg:text-6xl font-light tracking-[-0.04em] text-accent font-serif mb-16 text-balance max-w-3xl">
          Trusted by those who demand excellence
        </h2>

        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-6 mb-20">
          {stats.map((stat) => (
            <div 
              key={stat.label}
              className="text-center border border-primary/25 rounded-3xl p-8 bg-white/10"
            >
              <div className="text-4xl md:text-5xl font-serif text-primary mb-2">
                {stat.value}
              </div>
              <div className="font-sans text-sm text-foreground/70">
                {stat.label}
              </div>
            </div>
          ))}
        </div>

        {/* Testimonials */}
        <div className="grid md:grid-cols-3 gap-6">
          {testimonials.map((testimonial) => (
            <div 
              key={testimonial.author}
              className="border border-primary/25 rounded-3xl p-8 bg-white/15 backdrop-blur-sm"
            >
              <div className="flex gap-1 mb-6">
                {[...Array(5)].map((_, i) => (
                  <Star key={i} className="w-4 h-4 text-primary fill-primary" />
                ))}
              </div>
              
              <p className="font-serif text-lg text-foreground leading-7 mb-8">
                &ldquo;{testimonial.quote}&rdquo;
              </p>
              
              <div className="flex items-center gap-4">
                <div className="relative w-12 h-12 rounded-full overflow-hidden border border-primary/25">
                  <Image
                    src={testimonial.image}
                    alt={testimonial.author}
                    fill
                    className="object-cover"
                  />
                </div>
                <div>
                  <div className="font-sans text-sm font-medium text-accent">
                    {testimonial.author}
                  </div>
                  <div className="font-sans text-xs text-foreground/60">
                    {testimonial.location}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
