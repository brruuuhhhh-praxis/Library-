import React from 'react';
import { MessageCircle } from 'lucide-react';
import { WHATSAPP_CHANNEL_URL } from './libraryConfig.js';
import './member.css';

export default function WhatsAppFollow() {
  return <a className="wa-follow" href={WHATSAPP_CHANNEL_URL} target="_blank" rel="noopener noreferrer" aria-label="Follow the Shree Ji Library channel on WhatsApp">
    <MessageCircle size={20} aria-hidden="true" /><span>Follow the Shree Ji Library channel on WhatsApp</span>
  </a>;
}
