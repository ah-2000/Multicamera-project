# Multi-Camera Face Recognition System - Frontend

A professional Next.js interface for managing and monitoring a multi-camera face recognition system with area authorization capabilities.

## Features

- 📹 **Live Multi-Camera Monitoring** - Real-time video feeds with WebSocket streaming
- 👤 **Person Management** - Register and manage persons with face recognition
- 📷 **Camera Management** - Add, configure, and control multiple cameras
- 🚧 **Restricted Areas** - Define polygon zones on camera feeds
- 🔐 **Authorization System** - Manage camera and area access permissions
- 📊 **Detection Logs** - View and filter all face detection events
- 💼 **Professional UI** - Clean, simple, and intuitive interface

## Prerequisites

- Node.js 18+ and npm
- Backend API running (default: http://localhost:8000)

## Installation

1. Navigate to the frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
npm install
```

3. Configure environment variables:
Create a `.env.local` file in the frontend directory:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

4. Start the development server:
```bash
npm run dev
```

5. Open your browser and navigate to:
```
http://localhost:3000
```

## Project Structure

```
frontend/
├── src/
│   ├── app/                    # Next.js app directory
│   │   ├── dashboard/          # Dashboard pages
│   │   │   ├── cameras/        # Camera management
│   │   │   ├── persons/        # Person management
│   │   │   ├── areas/          # Restricted areas
│   │   │   ├── authorizations/ # Authorization rules
│   │   │   ├── logs/           # Detection logs
│   │   │   └── live/           # Live monitoring
│   │   ├── layout.tsx          # Root layout
│   │   └── globals.css         # Global styles
│   ├── lib/
│   │   └── api.ts              # API client
│   └── types/
│       └── index.ts            # TypeScript types
├── package.json
├── tsconfig.json
├── tailwind.config.ts
└── next.config.js
```

## Pages Overview

### Dashboard (`/dashboard`)
- System overview with statistics
- Quick action shortcuts
- System status monitoring

### Live Monitor (`/dashboard/live`)
- Real-time multi-camera feeds
- WebSocket streaming
- Camera controls (start/stop)
- Live detection overlays

### Cameras (`/dashboard/cameras`)
- Add/remove cameras
- Configure RTSP streams
- Start/stop individual cameras
- View camera status and stats

### Persons (`/dashboard/persons`)
- Register new persons with photos
- Edit person information
- Upload/update face images
- Manage person status (active/inactive)

### Restricted Areas (`/dashboard/areas`)
- Define polygon zones on cameras
- Interactive polygon drawing
- Link areas to cameras
- Edit and delete areas

### Authorizations (`/dashboard/authorizations`)
- Camera access permissions
- Restricted area access rules
- Grant/deny access per person
- Manage authorization status

### Detection Logs (`/dashboard/logs`)
- View all detection events
- Advanced filtering options
- Export to CSV
- Real-time statistics

## API Integration

The frontend communicates with the FastAPI backend through REST endpoints and WebSocket connections:

### REST API Endpoints
- `/api/v1/persons` - Person management
- `/api/v1/multi-camera` - Camera operations
- `/api/v1/areas` - Restricted areas
- `/api/v1/authorization` - Camera authorizations
- `/api/v1/area-auth` - Area authorizations
- `/api/v1/logs` - Detection logs

### WebSocket
- `/api/v1/multi-camera/ws` - Live video streaming

## Configuration

### Environment Variables
- `NEXT_PUBLIC_API_URL` - Backend API URL (default: http://localhost:8000)

### Customization
- **Colors**: Edit `tailwind.config.ts` to change the color scheme
- **Logo**: Modify the logo in `src/app/dashboard/layout.tsx`
- **Features**: Add/remove navigation items in the dashboard layout

## Building for Production

1. Build the application:
```bash
npm run build
```

2. Start the production server:
```bash
npm start
```

## Development Scripts

- `npm run dev` - Start development server
- `npm run build` - Build for production
- `npm start` - Start production server
- `npm run lint` - Run ESLint

## Technology Stack

- **Framework**: Next.js 14 (App Router)
- **Language**: TypeScript
- **Styling**: Tailwind CSS
- **Icons**: Lucide React
- **HTTP Client**: Axios
- **Notifications**: React Hot Toast
- **Date Handling**: date-fns

## Browser Support

- Chrome (recommended)
- Firefox
- Safari
- Edge

## Troubleshooting

### WebSocket Connection Issues
- Ensure backend is running and accessible
- Check CORS settings on backend
- Verify `NEXT_PUBLIC_API_URL` is correct

### Camera Feeds Not Showing
- Confirm cameras are started in backend
- Check browser console for errors
- Verify WebSocket connection is established

### API Errors
- Check backend logs
- Verify API URL configuration
- Ensure all required backend services are running

## Performance Tips

- Limit number of simultaneous camera feeds for best performance
- Use appropriate image quality settings in backend
- Close unused browser tabs
- Use modern browsers for better WebSocket performance

## Support

For issues or questions:
1. Check backend API logs
2. Review browser console errors
3. Verify configuration settings

## License

This project is part of the Multi-Camera Face Recognition System.
