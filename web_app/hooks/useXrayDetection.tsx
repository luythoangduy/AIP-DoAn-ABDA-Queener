'use client';

import { useState, useCallback, useMemo } from 'react';
import axios from 'axios';
import { Api } from '@/configs/api';

// Types for X-ray detection operations
export interface XrayDetectionResponse {
    is_xray: boolean;
    xray_probability: number;
    confidence_level: 'low' | 'medium' | 'high';
    model_available: boolean;
}

export interface XrayDetectionState {
    isDetecting: boolean;
    error: string | null;
    result: XrayDetectionResponse | null;
}

export interface XrayDetectionActions {
    detectXray: (imageFile: File) => Promise<XrayDetectionResponse | null>;
    clearError: () => void;
    clearResult: () => void;
}

export type UseXrayDetectionReturn = XrayDetectionState & XrayDetectionActions;

const useXrayDetection = (): UseXrayDetectionReturn => {
    // State
    const [state, setState] = useState<XrayDetectionState>({
        isDetecting: false,
        error: null,
        result: null,
    });

    // Helper function to update state
    const updateState = useCallback((updates: Partial<XrayDetectionState>) => {
        setState(prev => ({ ...prev, ...updates }));
    }, []);

    // Helper function to handle errors
    const handleError = useCallback((error: any, operation: string) => {
        console.error(`Error in ${operation}:`, error);
        const errorMessage = error.response?.data?.message || error.message || `Failed to ${operation}`;
        updateState({ error: errorMessage });
    }, [updateState]);

    // Detect X-ray image
    const detectXray = useCallback(async (imageFile: File): Promise<XrayDetectionResponse | null> => {
        try {
            updateState({ isDetecting: true, error: null, result: null });
            
            // Check if API endpoint is configured
            if (!Api.XrayDetection.DETECT_XRAY || Api.XrayDetection.DETECT_XRAY.trim() === '') {
                const errorMsg = 'X-ray detection API endpoint is not configured. Please set NEXT_PUBLIC_XRAY_DETECTION_API environment variable.';
                console.error(errorMsg);
                updateState({ 
                    error: errorMsg,
                    isDetecting: false 
                });
                return null;
            }
            
            // Create FormData and append the image
            const formData = new FormData();
            formData.append('image', imageFile);

            console.log("Validating X-ray image...", "Endpoint:", Api.XrayDetection.DETECT_XRAY);
            
            // Make the API call using plain axios (no auth needed for X-ray detection)
            const response = await axios.post(
                Api.XrayDetection.DETECT_XRAY,
                formData,
                {
                    headers: {
                        'Content-Type': 'multipart/form-data',
                    },
                }
            );

            // Check if response is HTML (indicates wrong endpoint or 404)
            if (typeof response.data === 'string' && response.data.trim().startsWith('<!DOCTYPE')) {
                const errorMsg = 'X-ray detection API endpoint returned HTML instead of JSON. Please check if the service is running and the endpoint URL is correct.';
                console.error(errorMsg);
                updateState({ 
                    error: errorMsg,
                    isDetecting: false 
                });
                return null;
            }

            // Validate response structure
            if (!response.data || typeof response.data !== 'object') {
                const errorMsg = 'Invalid response from X-ray detection API';
                console.error(errorMsg, response.data);
                updateState({ 
                    error: errorMsg,
                    isDetecting: false 
                });
                return null;
            }

            console.log("X-ray detection response:", response.data);
            
            const detectionResult: XrayDetectionResponse = response.data;
            
            updateState({
                result: detectionResult,
                isDetecting: false,
            });
            
            return detectionResult;
        } catch (error: any) {
            console.error("Error in detect X-ray image:", error);
            
            // Check if it's an HTML response error
            if (error.response?.data && typeof error.response.data === 'string' && error.response.data.trim().startsWith('<!DOCTYPE')) {
                const errorMsg = 'X-ray detection service is not available. Please check if the service is running and the endpoint URL is correct.';
                updateState({ 
                    error: errorMsg,
                    isDetecting: false 
                });
                return null;
            }
            
            handleError(error, 'detect X-ray image');
            updateState({ isDetecting: false });
            return null;
        }
    }, [updateState, handleError]);

    // Clear error
    const clearError = useCallback(() => {
        updateState({ error: null });
    }, [updateState]);

    // Clear result
    const clearResult = useCallback(() => {
        updateState({ result: null });
    }, [updateState]);

    // Memoized return value to prevent unnecessary re-renders
    const returnValue = useMemo(() => ({
        // State
        isDetecting: state.isDetecting,
        error: state.error,
        result: state.result,
        
        // Actions
        detectXray,
        clearError,
        clearResult,
    }), [
        state,
        detectXray,
        clearError,
        clearResult,
    ]);

    return returnValue;
};

export default useXrayDetection;

