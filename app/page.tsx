"use client"

import { useState, useEffect } from "react"
import { Header } from "@/components/header"
import { HeroSection } from "@/components/hero-section"
import { ClassesSection } from "@/components/classes-section"
import { MethodSection } from "@/components/method-section"
import { ExperienceSection } from "@/components/experience-section"
import { MembershipSection } from "@/components/membership-section"
import { Footer } from "@/components/footer"
import { MobileMenu } from "@/components/mobile-menu"

export default function JohnnyFitnessLuxurySite() {
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 50)
    }
    window.addEventListener("scroll", handleScroll)
    return () => window.removeEventListener("scroll", handleScroll)
  }, [])

  return (
    <main className="min-h-screen bg-background text-primary font-serif overflow-hidden selection:bg-primary selection:text-white">
      {/* Background gradient overlay */}
      <div className="fixed inset-0 pointer-events-none bg-[radial-gradient(circle_at_15%_8%,rgba(255,255,255,0.55),transparent_30%),radial-gradient(circle_at_90%_12%,rgba(184,155,94,0.16),transparent_32%),linear-gradient(180deg,rgba(255,255,255,0.18),transparent_40%)]" />

      <Header 
        scrolled={scrolled} 
        onMenuClick={() => setIsMobileMenuOpen(true)} 
      />
      
      <MobileMenu 
        isOpen={isMobileMenuOpen} 
        onClose={() => setIsMobileMenuOpen(false)} 
      />

      <HeroSection />
      <MethodSection />
      <ClassesSection />
      <ExperienceSection />
      <MembershipSection />
      <Footer />
    </main>
  )
}
