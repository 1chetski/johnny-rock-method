"use client"

import { Menu } from "lucide-react"

interface HeaderProps {
  scrolled: boolean
  onMenuClick: () => void
}

export function Header({ scrolled, onMenuClick }: HeaderProps) {
  const navLinks = [
    { href: "#method", label: "Method" },
    { href: "#experience", label: "Experience" },
    { href: "#classes", label: "Classes" },
    { href: "#membership", label: "Membership" },
  ]

  return (
    <header 
      className={`fixed top-0 left-0 right-0 z-50 border-b border-primary/25 transition-all duration-300 ${
        scrolled ? "bg-background/95 backdrop-blur-xl shadow-sm" : "bg-background/82 backdrop-blur-xl"
      }`}
    >
      <div className="max-w-7xl mx-auto px-6 py-5 flex items-center justify-between">
        <a href="#" className="uppercase tracking-[0.42em] text-sm text-accent font-sans">
          Johnny Fitness
        </a>
        
        <nav className="hidden md:flex gap-9 text-xs uppercase tracking-[0.22em] text-secondary font-sans">
          {navLinks.map((link) => (
            <a 
              key={link.href}
              href={link.href} 
              className="hover:text-accent transition-colors duration-200"
            >
              {link.label}
            </a>
          ))}
        </nav>
        
        <div className="flex items-center gap-4">
          <a 
            href="#membership"
            className="hidden sm:block bg-primary text-primary-foreground px-6 py-3 rounded-full text-xs uppercase tracking-[0.22em] font-sans shadow-[0_10px_30px_rgba(121,92,35,0.18)] hover:translate-y-[-2px] hover:shadow-[0_14px_38px_rgba(121,92,35,0.25)] transition-all duration-200"
          >
            Train With Johnny
          </a>
          
          <button 
            onClick={onMenuClick}
            className="md:hidden p-2 text-accent hover:text-primary transition-colors"
            aria-label="Open menu"
          >
            <Menu className="w-6 h-6" />
          </button>
        </div>
      </div>
    </header>
  )
}
