"use client"

import { X } from "lucide-react"
import { useEffect } from "react"

interface MobileMenuProps {
  isOpen: boolean
  onClose: () => void
}

export function MobileMenu({ isOpen, onClose }: MobileMenuProps) {
  const navLinks = [
    { href: "#method", label: "Method" },
    { href: "#experience", label: "Experience" },
    { href: "#classes", label: "Classes" },
    { href: "#membership", label: "Membership" },
  ]

  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = "hidden"
    } else {
      document.body.style.overflow = ""
    }
    return () => {
      document.body.style.overflow = ""
    }
  }, [isOpen])

  return (
    <div 
      className={`fixed inset-0 z-[100] transition-all duration-300 ${
        isOpen ? "visible opacity-100" : "invisible opacity-0"
      }`}
    >
      {/* Backdrop */}
      <div 
        className="absolute inset-0 bg-black/40 backdrop-blur-sm"
        onClick={onClose}
      />
      
      {/* Menu panel */}
      <div 
        className={`absolute top-0 right-0 h-full w-full max-w-sm bg-background border-l border-primary/25 shadow-2xl transition-transform duration-300 ${
          isOpen ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <div className="flex flex-col h-full p-8">
          <div className="flex justify-between items-center mb-12">
            <span className="uppercase tracking-[0.42em] text-sm text-accent font-sans">
              Menu
            </span>
            <button 
              onClick={onClose}
              className="p-2 text-accent hover:text-primary transition-colors"
              aria-label="Close menu"
            >
              <X className="w-6 h-6" />
            </button>
          </div>
          
          <nav className="flex flex-col gap-6">
            {navLinks.map((link) => (
              <a 
                key={link.href}
                href={link.href}
                onClick={onClose}
                className="text-2xl font-serif text-foreground hover:text-accent transition-colors duration-200"
              >
                {link.label}
              </a>
            ))}
          </nav>
          
          <div className="mt-auto">
            <a 
              href="#membership"
              onClick={onClose}
              className="block w-full text-center bg-primary text-primary-foreground px-6 py-4 rounded-full text-sm uppercase tracking-[0.22em] font-sans shadow-[0_10px_30px_rgba(121,92,35,0.18)] hover:translate-y-[-2px] transition-all duration-200"
            >
              Train With Johnny
            </a>
          </div>
        </div>
      </div>
    </div>
  )
}
